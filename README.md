# NEXUS SCANNER

Telegram market-monitoring bot using the Betwatch football live feed.

## Setup

1. Install Python 3.12.
2. Copy `.env.example` to `.env` and enter fresh credentials.
3. Run `pip install -r requirements.txt`.
4. Run `python main.py`.

For GitHub Actions, add `BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `BETWATCH_API_KEY`, and optionally `BETWATCH_BASE_URL` as repository Actions secrets, then run the `NEXUS SCANNER` workflow manually.

## Commands

`/start`, `/help`, `/status`, `/scan`, `/countries`, `/bigmoney`, `/steam`, `/suspicious`, `/top`, `/history`, `/stats`, `/settings`, `/pause`, `/resume`.

## Notes

- The scanner monitors CO, PY, IN, GR, EC, MX, UG and KE when those events are present in the Betwatch live feed.
- Betwatch matched volume is cumulative. The scanner compares consecutive observations for odds movement and stores a local SQLite history.
- The risk score is a transparent heuristic, not machine learning and not proof of match manipulation.
- GitHub-hosted runners have finite execution limits; for continuous 24/7 operation use an always-on VPS or hosting service.
