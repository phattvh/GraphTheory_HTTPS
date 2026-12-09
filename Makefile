# SPDX-License-Identifier: Apache-2.0
.PHONY: help up down logs seed seed-demo db-reset check lint dependencies dist test test-host test-backend clean

PYTHON ?= python3
COMPOSE ?= docker compose
NAME ?= GraphTheory_HTTPS
VERSION ?= 1.1.0

help:
	@echo "Các lệnh dùng chung cho GraphTheory_HTTPS:"
	@echo "  make up            Khởi chạy 3 container Docker (postgres, fastapi, caddy)"
	@echo "  make down          Dừng các container Docker"
	@echo "  make logs          Xem log realtime của các container"
	@echo "  make seed          Nạp dữ liệu mẫu chuẩn vào PostgreSQL (1 kỳ thi, 15 môn, 100 SV, 10 phòng, 300 đăng ký)"
	@echo "  make seed-demo     Nạp dữ liệu mẫu + chạy xếp lịch DSatur + công bố kỳ thi (sẵn sàng demo Admin & SV)"
	@echo "  make db-reset      Khởi tạo lại toàn bộ volume PostgreSQL (chạy lại init.sql) và nạp lại dữ liệu mẫu (chỉ dùng cho dev)"
	@echo "  make check         Chạy toàn bộ kiểm tra chất lượng (lint + test)"
	@echo "  make lint          Kiểm tra cú pháp Python, phụ thuộc/license (DEPENDENCIES.md) & toàn vẹn tài liệu"
	@echo "  make dependencies  Sinh lại DEPENDENCIES.md từ requirements.txt, docker-compose.yml và web/*.html"
	@echo "  make dist          Đóng gói mã nguồn phát hành dist/$(NAME)-$(VERSION).tar.gz + SHA256SUMS"
	@echo "  make test          Chạy toàn bộ 53 bộ kiểm thử (host + container fastapi)"
	@echo "  make test-host     Chạy 26 bộ kiểm thử HTTP / Frontend / Docs / OSS Craft từ máy host"
	@echo "  make test-backend  Chạy 27 bộ kiểm thử CSDL / Thuật toán / RBAC trong container"
	@echo "  make clean         Dọn thư mục cache (__pycache__, .pytest_cache, .ruff_cache, dist)"

up:
	$(COMPOSE) up -d --build

down:
	$(COMPOSE) down

logs:
	$(COMPOSE) logs -f --tail=100

seed:
	$(COMPOSE) exec -T fastapi python scripts/seed.py

seed-demo:
	$(COMPOSE) exec -T fastapi python scripts/seed.py --demo

db-reset:
	$(COMPOSE) down -v
	$(COMPOSE) up -d
	$(MAKE) seed

check: lint test

lint:
	$(PYTHON) -m compileall -q backend scripts tests
	$(PYTHON) scripts/dependencies.py --check
	$(PYTHON) tests/docs_test.py

dependencies:
	$(PYTHON) scripts/dependencies.py

dist:
	rm -rf dist && mkdir -p dist
	git archive --format=tar.gz --prefix=$(NAME)-$(VERSION)/ -o dist/$(NAME)-$(VERSION).tar.gz HEAD
	cd dist && sha256sum $(NAME)-$(VERSION).tar.gz > SHA256SUMS

test: test-host test-backend

test-host:
	$(PYTHON) tests/docker_setup_test.py
	$(PYTHON) tests/caddy_config_test.py
	$(PYTHON) tests/auth_test.py
	$(PYTHON) tests/master_data_api_test.py
	$(PYTHON) tests/layout_test.py
	$(PYTHON) tests/login_test.py
	$(PYTHON) tests/api_client_test.py
	$(PYTHON) tests/student_room_ui_test.py
	$(PYTHON) tests/bulk_delete_ui_test.py
	$(PYTHON) tests/import_ui_test.py
	$(PYTHON) tests/graph_ui_test.py
	$(PYTHON) tests/graph_api_ui_test.py
	$(PYTHON) tests/graph_node_modal_ui_test.py
	$(PYTHON) tests/graph_layout_legend_ui_test.py
	$(PYTHON) tests/publish_exam_ui_test.py
	$(PYTHON) tests/schedule_ui_test.py
	$(PYTHON) tests/calendar_ui_test.py
	$(PYTHON) tests/student_portal_test.py
	$(PYTHON) tests/print_schedule_ui_test.py
	$(PYTHON) tests/account_lifecycle_ui_test.py
	$(PYTHON) tests/lifecycle_audit_pagination_test.py
	$(PYTHON) tests/stats_ui_test.py
	$(PYTHON) tests/performance_optimization_test.py
	$(PYTHON) tests/saigonos_craft_test.py
	$(PYTHON) tests/day8_frontend_e2e_test.py
	$(PYTHON) tests/docs_test.py

test-backend:
	$(COMPOSE) exec -T fastapi python tests/db_schema_test.py
	$(COMPOSE) exec -T fastapi python tests/backend_db_test.py
	$(COMPOSE) exec -T fastapi python tests/models_schemas_test.py
	$(COMPOSE) exec -T fastapi python tests/import_service_test.py
	$(COMPOSE) exec -T fastapi python tests/import_api_test.py
	$(COMPOSE) exec -T fastapi python tests/ky_thi_cascade_qa_test.py
	$(COMPOSE) exec -T fastapi python tests/seed_test.py
	$(COMPOSE) exec -T fastapi python tests/graph_builder_test.py
	$(COMPOSE) exec -T fastapi python tests/dsatur_test.py
	$(COMPOSE) exec -T fastapi python tests/welsh_powell_test.py
	$(COMPOSE) exec -T fastapi python tests/room_allocator_test.py
	$(COMPOSE) exec -T fastapi python tests/overflow_allocator_test.py
	$(COMPOSE) exec -T fastapi python tests/verifier_test.py
	$(COMPOSE) exec -T fastapi python tests/graph_analytics_test.py
	$(COMPOSE) exec -T fastapi python tests/graph_sql_test.py
	$(COMPOSE) exec -T fastapi python tests/scheduler_pipeline_test.py
	$(COMPOSE) exec -T fastapi python tests/shift_time_mapping_test.py
	$(COMPOSE) exec -T fastapi python tests/schedule_persistence_test.py
	$(COMPOSE) exec -T fastapi python tests/schedule_compare_api_test.py
	$(COMPOSE) exec -T fastapi python tests/scheduling_edge_cases_test.py
	$(COMPOSE) exec -T fastapi python tests/schedule_api_test.py
	$(COMPOSE) exec -T fastapi python tests/student_schedule_api_test.py
	$(COMPOSE) exec -T fastapi python tests/export_schedule_csv_test.py
	$(COMPOSE) exec -T fastapi python tests/exam_graph_api_test.py
	$(COMPOSE) exec -T fastapi python tests/exam_stats_api_test.py
	$(COMPOSE) exec -T fastapi python tests/rbac_test.py
	$(COMPOSE) exec -T fastapi python -W error tests/security_test.py

clean:
	rm -rf .pytest_cache .ruff_cache htmlcov .coverage dist
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
