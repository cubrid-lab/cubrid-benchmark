# Roadmap

> **Last updated**: 2026-03-22 (links updated 2026-10-14).
>
> **Status:** the phases below are the March 2026 plan. The maintained scope is now same-server
> regression measurement of the CUBRID Python stack; see `README.md` ("Current Experiments" and
> "Measured Python Versions"). Cross-database items (Track A efficiency ratios against
> PyMySQL, Track B CUBRID vs MySQL) are historical, not current targets.
> The SeaORM benchmark lane was retired on 2027-01-01; the archived plan does
> not create a new Diesel benchmark commitment.
>
> This roadmap reflects current priorities.

## Links

- 📋 [GitHub Milestones](https://github.com/cubrid-lab/cubrid-benchmark/milestones)
- 📝 [Benchmark Plan](BENCHMARK_PLAN.md)

## Next Release — v1.0 — Comprehensive Benchmarks

See [BENCHMARK_PLAN.md](BENCHMARK_PLAN.md) for the detailed two-track strategy.

### Phase 1 (Immediate)
- Canonical dataset schema (`kv`, `orders`, `order_items`)
- Core scenario YAML files for Python, Go, TypeScript raw drivers
- Tier 0–1 baseline benchmarks with existing benchforge workers
- Track A efficiency ratios for all 3 languages

### Phase 2 (Short-term)
- ORM benchmarks: SQLAlchemy, GORM, Drizzle via ORM workers
- Prepared statement scenario variants
- Nightly CI workflow with regression detection
- Track B comparison using Go prepared-statement results

### Phase 3 (Medium-term)
- Rust external worker (cubrid-rs + sqlx)
- Rust ORM benchmarks (SeaORM)
- Tier 3b/3c concurrency stress (50/100 connections)
- Tier 4 soak/leak testing with resource sampling
- GitHub Pages dashboard with trend lines

## Compatibility

- Maintained Python lanes: Python 3.11+ (archival lane 3.10), CUBRID 10.2–11.4 (see `python/lanes.json`)
- Track B research: Node.js 20, Go 1.22, Rust 1.75; CUBRID 11.2 via `docker/compose.yml`
- Docker-based reproducible environment
