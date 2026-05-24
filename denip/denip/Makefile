.PHONY: install-rtk rtk-test rtk-lint rtk-status backend-run frontend-serve

install-rtk:
	bash scripts/install_rtk.sh

rtk-test:
	rtk pytest backend/tests

rtk-lint:
	rtk ruff check backend/app backend/tests

rtk-status:
	rtk git status

backend-run:
	cd backend && uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

frontend-serve:
	cd frontend && python3 -m http.server 5173