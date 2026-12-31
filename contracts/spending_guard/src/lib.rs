//! OrbitPay Spending Guard — on-chain policy registry for AI-agent payments.
//!
//! The off-chain OrbitPay Guard evaluates a payment intent before signing.
//! This Soroban contract is the on-chain counterpart: a human admin sets
//! per-transaction and daily caps plus a destination allowlist, and every
//! `authorize` call is checked against that policy and recorded. Denied
//! requests never consume the daily budget. Amounts are in stroops
//! (1 XLM = 10_000_000 stroops) or the smallest unit of any asset the
//! admin chooses to govern.
#![no_std]
use soroban_sdk::{contract, contractimpl, contracttype, symbol_short, Address, Env};

#[contracttype]
#[derive(Clone)]
pub enum DataKey {
    Admin,
    MaxPerTx,
    MaxPerDay,
    Allow(Address),
    SpentDay(u64),
    TotalApproved,
    TotalDenied,
}

#[contract]
pub struct SpendingGuard;

#[contractimpl]
impl SpendingGuard {
    /// Initialize once with the human admin and spending caps (stroops).
    pub fn init(env: Env, admin: Address, max_per_tx: i128, max_per_day: i128) {
        if env.storage().instance().has(&DataKey::Admin) {
            panic!("already initialized");
        }
        admin.require_auth();
        env.storage().instance().set(&DataKey::Admin, &admin);
        env.storage().instance().set(&DataKey::MaxPerTx, &max_per_tx);
        env.storage().instance().set(&DataKey::MaxPerDay, &max_per_day);
        env.storage().instance().set(&DataKey::TotalApproved, &0u64);
        env.storage().instance().set(&DataKey::TotalDenied, &0u64);
    }

    fn admin(env: &Env) -> Address {
        env.storage()
            .instance()
            .get(&DataKey::Admin)
            .expect("not initialized")
    }

    /// Admin: update caps.
    pub fn set_caps(env: Env, max_per_tx: i128, max_per_day: i128) {
        Self::admin(&env).require_auth();
        env.storage().instance().set(&DataKey::MaxPerTx, &max_per_tx);
        env.storage().instance().set(&DataKey::MaxPerDay, &max_per_day);
    }

    /// Admin: allow or remove a destination.
    pub fn set_allowlist(env: Env, destination: Address, allowed: bool) {
        Self::admin(&env).require_auth();
        env.storage()
            .persistent()
            .set(&DataKey::Allow(destination), &allowed);
    }

    pub fn is_allowlisted(env: Env, destination: Address) -> bool {
        env.storage()
            .persistent()
            .get(&DataKey::Allow(destination))
            .unwrap_or(false)
    }

    pub fn get_caps(env: Env) -> (i128, i128) {
        let per_tx: i128 = env.storage().instance().get(&DataKey::MaxPerTx).unwrap_or(0);
        let per_day: i128 = env.storage().instance().get(&DataKey::MaxPerDay).unwrap_or(0);
        (per_tx, per_day)
    }

    fn day_bucket(env: &Env) -> u64 {
        env.ledger().timestamp() / 86_400
    }

    pub fn spent_today(env: Env) -> i128 {
        env.storage()
            .persistent()
            .get(&DataKey::SpentDay(Self::day_bucket(&env)))
            .unwrap_or(0)
    }

    pub fn stats(env: Env) -> (u64, u64) {
        let approved: u64 = env.storage().instance().get(&DataKey::TotalApproved).unwrap_or(0);
        let denied: u64 = env.storage().instance().get(&DataKey::TotalDenied).unwrap_or(0);
        (approved, denied)
    }

    /// Check a payment intent against policy and record the outcome.
    /// Returns true only if allowlisted, within per-tx cap, and within the
    /// remaining daily cap. Approved amounts consume daily budget; denied
    /// amounts never do. Emits `approved` / `denied` events for audit.
    pub fn authorize(env: Env, destination: Address, amount: i128) -> bool {
        let (max_per_tx, max_per_day) = Self::get_caps(env.clone());
        let spent = Self::spent_today(env.clone());
        let allowed = amount > 0
            && Self::is_allowlisted(env.clone(), destination.clone())
            && amount <= max_per_tx
            && spent + amount <= max_per_day;
        if allowed {
            env.storage()
                .persistent()
                .set(&DataKey::SpentDay(Self::day_bucket(&env)), &(spent + amount));
            let (approved, _) = Self::stats(env.clone());
            env.storage()
                .instance()
                .set(&DataKey::TotalApproved, &(approved + 1));
            env.events()
                .publish((symbol_short!("approved"), destination), amount);
        } else {
            let (_, denied) = Self::stats(env.clone());
            env.storage()
                .instance()
                .set(&DataKey::TotalDenied, &(denied + 1));
            env.events()
                .publish((symbol_short!("denied"), destination), amount);
        }
        allowed
    }
}

#[cfg(test)]
mod test {
    use super::*;
    use soroban_sdk::testutils::Address as _;

    #[test]
    fn policy_flow() {
        let env = Env::default();
        env.mock_all_auths();
        let contract_id = env.register(SpendingGuard, ());
        let client = SpendingGuardClient::new(&env, &contract_id);
        let admin = Address::generate(&env);
        let merchant = Address::generate(&env);
        let stranger = Address::generate(&env);
        // Caps: 5 XLM per tx, 20 XLM per day, in stroops.
        client.init(&admin, &50_000_000, &200_000_000);
        client.set_allowlist(&merchant, &true);

        // Approved compliant payment consumes budget.
        assert!(client.authorize(&merchant, &15_000_000));
        assert_eq!(client.spent_today(), 15_000_000);
        // Over per-tx cap denied, budget untouched.
        assert!(!client.authorize(&merchant, &9_990_000_000));
        assert_eq!(client.spent_today(), 15_000_000);
        // Stranger destination denied.
        assert!(!client.authorize(&stranger, &10_000_000));
        // Daily cap: 15 + 50 + 50 + 50 + 50 = 215 > 200, last ones denied.
        assert!(client.authorize(&merchant, &50_000_000));
        assert!(client.authorize(&merchant, &50_000_000));
        assert!(client.authorize(&merchant, &50_000_000));
        assert!(!client.authorize(&merchant, &50_000_000));
        assert_eq!(client.spent_today(), 165_000_000);
        let (approved, denied) = client.stats();
        assert_eq!(approved, 4);
        assert_eq!(denied, 3);
    }
}
