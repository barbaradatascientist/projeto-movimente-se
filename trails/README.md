# Módulo `trails` — Trilhas em grupo

API para criar trilhas, listar/filtrar, ver detalhes, inscrever-se, cancelar
inscrição e registrar o trajeto (GPS) percorrido.

Feito em Django + Django REST Framework, dentro do projeto Django existente.

## Como rodar

```bash
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser  # para ter um usuário e testar logado
python manage.py runserver
```

A API fica em `http://localhost:8000/api/trails`. Abrindo essa URL no navegador
aparece a interface navegável do DRF, onde dá para testar as rotas
(faça login pelo `/admin` antes para testar as rotas que exigem autenticação).

## Testes

```bash
python manage.py test trails
```

## Autenticação

Enquanto o módulo de usuários não existe, a API usa a autenticação do próprio
Django (sessão do `/admin` ou HTTP Basic). Quando o login com JWT ficar pronto,
basta trocar `DEFAULT_AUTHENTICATION_CLASSES` em `config/settings.py`.

- Rotas de leitura (`GET /trails`, `GET /trails/:id`) são públicas.
- As demais exigem login. Sem login a resposta é `403`.

## Modelos

| Modelo | O que guarda |
|---|---|
| `Trail` | A trilha: nome, descrição, dificuldade, cidade/UF, ponto de encontro, coordenadas, distância, data/hora, vagas, criador |
| `Enrollment` | Inscrição de um usuário numa trilha. Status `ativa` ou `cancelada` (cancelar não apaga o registro) |
| `TrackRecord` | Trajeto GPS registrado por um participante: lista de pontos e distância calculada |

Dificuldades aceitas: `facil`, `moderada`, `dificil`.

---

## Rotas

### `POST /trails` — criar trilha

Login obrigatório. O criador é sempre o usuário logado.

```json
{
  "name": "Pico do Itacolomi",
  "description": "Subida com vista para Ouro Preto",
  "difficulty": "moderada",
  "city": "Ouro Preto",
  "state": "MG",
  "meeting_point": "Portaria do parque",
  "latitude": -20.4286,
  "longitude": -43.4822,
  "distance_km": 8.5,
  "starts_at": "2026-12-12T07:00:00-03:00",
  "max_participants": 12
}
```

Obrigatórios: `name`, `difficulty`, `city`, `state`, `starts_at`, `max_participants`.

Validações: `starts_at` no futuro; `state` com 2 letras; `max_participants` ≥ 1;
`latitude` e `longitude` juntas ou nenhuma.

Resposta `201`:

```json
{
  "id": 1,
  "name": "Pico do Itacolomi",
  "difficulty": "moderada",
  "city": "Ouro Preto",
  "state": "MG",
  "starts_at": "2026-12-12T10:00:00Z",
  "max_participants": 12,
  "enrolled_count": 0,
  "spots_left": 12,
  "created_by": {"id": 3, "username": "guia"},
  "...": "demais campos"
}
```

### `GET /trails` — listar trilhas

Pública e paginada (20 por página, use `?page=2`). Por padrão mostra só
trilhas que ainda vão acontecer, ordenadas pela data.

| Parâmetro | Exemplo | Efeito |
|---|---|---|
| `difficulty` | `dificil` ou `facil,moderada` | Filtra por uma ou mais dificuldades. Valor inválido → `400` |
| `location` | `ouro preto` ou `MG` | Busca no nome da cidade, na UF ou no ponto de encontro |
| `city` | `Ouro Preto` | Cidade exata (sem diferenciar maiúsculas) |
| `state` | `MG` | UF exata |
| `search` | `pico` | Busca no nome e na descrição |
| `activity_type` | `corrida` ou `trilha,caminhada` | Filtra por um ou mais tipos de atividade (slugs de `GET /activity-types`). Valor desconhecido → `400` |
| `include_past` | `true` | Inclui atividades que já aconteceram, foram realizadas ou canceladas (por padrão só aparecem as ativas e futuras) |

Todos os filtros se combinam. O tipo é obrigatório ao criar uma atividade (`activity_type`; para "Outros" informe também `custom_type_name`). Opções reais para montar filtros: `GET /trails/filter-options`.

Exemplo: `GET /trails?difficulty=dificil&state=MG`

```json
{
  "count": 1,
  "next": null,
  "previous": null,
  "results": [ { "id": 1, "name": "Pico da Bandeira", "spots_left": 4, "...": "..." } ]
}
```

### `GET /trails/:id` — detalhar trilha

Pública. Traz tudo da listagem e mais:

- `participants`: lista `{id, username, enrolled_at}` dos inscritos ativos
- `is_enrolled`: `true` se o usuário logado está inscrito

`404` se a trilha não existe.

### `POST /trails/:id/enroll` — inscrever-se

Login obrigatório. Sem corpo.

| Resposta | Quando |
|---|---|
| `201` | Inscrição feita (ou reativada, se tinha sido cancelada) |
| `400` | A trilha já começou ou já aconteceu |
| `404` | Trilha não existe |
| `409` | Já inscrito, ou não há mais vagas |

### `DELETE /trails/:id/enroll` — cancelar inscrição

Login obrigatório. Cancela a inscrição do próprio usuário e libera a vaga.

| Resposta | Quando |
|---|---|
| `204` | Cancelada |
| `400` | A trilha já começou |
| `404` | Trilha não existe ou o usuário não está inscrito |

### `POST /trails/:id/tracks` — registrar trajeto (GPS)

Login obrigatório. Só inscritos ativos (ou o criador da trilha) podem registrar.
O app envia os pontos de uma vez, ao final da atividade. A distância é
calculada no servidor (fórmula de Haversine).

```json
{
  "points": [
    {"lat": -20.4286, "lng": -43.4822, "timestamp": "2026-12-12T07:05:00-03:00"},
    {"lat": -20.4250, "lng": -43.4800, "timestamp": "2026-12-12T07:20:00-03:00"}
  ]
}
```

Mínimo 2 e máximo 10.000 pontos. `timestamp` é opcional.
Resposta `201` com `distance_km`, `started_at` e `finished_at`.
`403` se o usuário não está inscrito.

### `GET /trails/:id/tracks` — meus trajetos nesta trilha

Login obrigatório. Retorna **só os trajetos do próprio usuário**: localização é
dado pessoal, então ninguém vê o trajeto de outra pessoa.

---

## Próximos passos (fase 2)

- Envio de pontos em tempo real durante a atividade (hoje é tudo no final).
- Editar e excluir trilha (só o criador).
- Filtro por raio de distância a partir da localização do usuário.
- Trocar autenticação por JWT quando o módulo `users` estiver pronto.

---

> **Atualização:** todas as rotas acima agora ficam sob o prefixo `/api/` (ex.: `/api/trails`).
> Autenticação por sessão (`/api/auth/*`, app `users`). Novidades: `PATCH`/`DELETE /api/trails/:id`
> (só o guia), `GET /api/me/trails`, `GET /api/me/enrollments`. A lista `participants` só é
> devolvida ao guia da trilha, e usuários são identificados por `name` (nunca pelo e-mail).
> Detalhes em `docs/DOCUMENTACAO.md`.
