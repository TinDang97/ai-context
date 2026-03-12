.PHONY: up down logs reset langflow-port chatwoot-prepare test

up:
	docker compose up -d

down:
	docker compose down

logs:
	docker compose logs -f

reset:
	docker compose down -v && rm -rf ./data && docker compose up -d

langflow-port:
	docker run --rm -it \
		--network ai-context_internal \
		-p 7860:7860 \
		alpine/socat TCP-LISTEN:7860,fork TCP:langflow:7860

chatwoot-prepare:
	docker compose run --rm chatwoot bundle exec rails db:chatwoot_prepare

test:
	docker compose exec fastapi pytest tests/ -x -q
