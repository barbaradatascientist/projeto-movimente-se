# Documentação técnica — Movimente-se

## 1. Apresentação do projeto

**Movimente-se** é uma plataforma que incentiva a prática de atividades físicas gratuitas em espaços públicos. Muita gente não tem condição de pagar academia ou companhia para se exercitar; aqui, *guias* publicam atividades (ciclismo, trilha, caminhada, corrida, vôlei, futebol, basquete, yoga, academia ao ar livre ou outras) com data, local e número de vagas, e outras pessoas se inscrevem para praticar em grupo. Quem quer ir além se organiza em **comunidades**, com feed de publicações, desafios coletivos e conversas privadas.

**Objetivo social:** acesso gratuito à atividade física, uso de espaços públicos, formação de grupos e novas conexões.

**Como funciona:**
1. A pessoa cria conta (e pode enviar uma foto de perfil).
2. Qualquer usuário pode publicar uma atividade — **pública** (todos veem) ou **exclusiva** de uma comunidade da qual faça parte.
3. Interessados se inscrevem (respeitando vagas) e acompanham suas inscrições; o guia vê quem se inscreveu.
4. Qualquer usuário pode criar uma comunidade e se tornar **líder**; outros entram como **membros** e o líder pode nomear **moderadores**.
5. Dentro da comunidade: feed (texto + foto, curtidas, comentários só de texto, marcação de amigos), desafios com metas — **o progresso é registrado por meio de publicações** —, sugestões de desafio aprovadas pelo líder, lista de integrantes e conversa privada com outro integrante.
6. **Amizades:** busca de pessoas, solicitações, lista de amigos, convite de amigos para atividades e conversa privada entre amigos.
7. **Chat em grupo de cada atividade** (organizador + inscritos), encerrado automaticamente quando a atividade termina, e **notificações** dentro da plataforma.

**Tecnologias:** Python 3, Django 6.1, Django REST Framework 3.18, Pillow (validação de imagens), SQLite, HTML/CSS/JavaScript puro.

## 2. Arquitetura do sistema

O frontend é uma página única servida pelo Django (`core`). O JavaScript chama a API REST (JSON) na **mesma origem**, autenticando por **cookie de sessão** (por isso não há CORS). Uploads (fotos) usam `multipart/form-data` e ficam na pasta `media/`.

```mermaid
flowchart LR
    B[Navegador<br/>HTML + CSS + JS] -- "GET /" --> C[core<br/>página e estáticos]
    B -- "fetch /api/..." --> U[users<br/>conta, login, foto]
    B -- "fetch /api/..." --> T[trails<br/>atividades e inscrições]
    B -- "fetch /api/..." --> M[communities<br/>comunidades, feed, desafios]
    B -- "fetch /api/..." --> H[chat<br/>conversas e chat das atividades]
    B -- "fetch /api/..." --> F2[friends<br/>amizades]
    B -- "fetch /api/..." --> N[notifications<br/>avisos]
    T -. "visibilidade / membros" .-> M
    F2 -. "amigos" .-> M
    F2 -. "amigos" .-> H
    N -. "avisos" .-> M
    N -. "avisos" .-> H
    M -. "progresso (trajetos, inscrições)" .-> T
    U --> O[(Django ORM)]
    T --> O
    M --> O
    H --> O
    F2 --> O
    N --> O
    O --> D[(db.sqlite3)]
    M --> F[(media/ — imagens)]
    U --> F
```

| App Django | Responsabilidade |
|---|---|
| `config` | Configurações (`settings.py`) e roteamento raiz (`urls.py`) |
| `core` | Página (`templates/core/index.html`), `static/script.js`, `communities.js`, `chat.js`, `social.js`, `css/style.css`; utilitários de imagem (`images.py`) e de teste (`testing.py`) |
| `users` | Cadastro, login, logout, `/me`, foto de perfil (`Profile`) |
| `trails` | Atividades, **tipos de atividade**, status (ativa/realizada/cancelada), inscrições, convites, trajetos GPS, visibilidade pública/exclusiva, filtros |
| `communities` | Comunidades, papéis, feed (marcações), curtidas, comentários, desafios, **sugestões de desafio** e progresso por publicação |
| `chat` | Conversas individuais e **chat em grupo das atividades** |
| `friends` | Busca de usuários, solicitações e lista de amizades |
| `notifications` | Avisos internos (sem e-mail/push) com contador e destino |

> **Decisão de modelagem:** "atividade" é o módulo `trails` já existente (não foi criado app `activities` duplicado).

## 3. Tecnologias utilizadas

| Tecnologia | O que é | Por que | Papel |
|---|---|---|---|
| Python | Linguagem | Exigência do projeto; simples | Todo o backend |
| Django | Framework web | ORM, auth, admin, migrations | Estrutura do servidor |
| Django REST Framework | Biblioteca de APIs | Serializers, views, permissões | Endpoints JSON |
| Pillow | Biblioteca de imagens | Verifica se o arquivo é mesmo uma imagem e seu formato | Validação de fotos |
| SQLite | Banco em arquivo | Gratuito, sem servidor | Persistência |
| JavaScript (`fetch`) | Linguagem do navegador | Sem dependências | Frontend chama a API |

## 4. Estrutura de diretórios

```
config/        settings.py, urls.py
core/          views.py (home), images.py, testing.py, templates/core/index.html,
               static/script.js (núcleo, Explorar, filtros, perfil), static/communities.js, static/chat.js, static/social.js (amigos, convites, notificações), static/css/style.css
users/         models.py (Profile), serializers.py, services.py, views.py, urls.py, tests/
trails/        models.py, serializers.py, services.py, views.py, urls.py, migrations/, tests/
communities/   models.py, progress.py, services.py, serializers.py, views.py, urls.py, tests/
chat/          models.py, services.py, serializers.py, views.py, urls.py, tests/
friends/       models.py, services.py, serializers.py, views.py, urls.py, tests/
notifications/ models.py, services.py, serializers.py, views.py, urls.py, tests/
media/         uploads (criada automaticamente; não versionada)
docs/          DOCUMENTACAO.md
requirements.txt   .env.example
backend/, frontend/  pastas vazias (.gitkeep) do scaffold inicial, não utilizadas
```

## 5. Arquitetura do banco de dados

Banco: **SQLite** (`db.sqlite3` na raiz; caminho alterável por `DJANGO_DB_PATH`). Todas as tabelas são criadas por migrations.

| Tabela | Campos principais | Restrições |
|---|---|---|
| `auth_user` (Django) | `id` PK, `username` (= e-mail minúsculo), `email`, `first_name` (nome), `password` (hash) | `username` único |
| `users_profile` | `id`, `user_id` FK 1‑1, `avatar` (caminho da imagem, nulo) | 1 perfil por usuário (criado sob demanda) |
| `trails_activitytype` | `id`, `slug` (único), `name`, `order`, `is_other`, `active` | **UNIQUE(slug)**; seed de 10 tipos pela migration |
| `trails_trail` | `id`, `name`, `description`, **`activity_type_id`** FK (PROTECT), `custom_type_name`, **`status`** (`ativa`\|`realizada`\|`cancelada`), **`visibility`** (`publica`\|`comunidade`), **`community_id`** FK nula, `difficulty`, `city`, `state`, `meeting_point`, `latitude`, `longitude`, `distance_km`, `starts_at`, `max_participants`, `created_by_id` FK | `CHECK`: pública ⇒ sem comunidade; exclusiva ⇒ com comunidade |
| `trails_enrollment` | `id`, `trail_id` FK, `user_id` FK, `status` (`ativa`\|`cancelada`), `enrolled_at`, `cancelled_at` | **UNIQUE(trail, user)** |
| `trails_activityinvitation` | `id`, `trail_id`, `inviter_id`, `invitee_id`, `created_at` | **UNIQUE(trail, inviter, invitee)**, `CHECK(inviter ≠ invitee)` |
| `trails_trackrecord` | `id`, `trail_id`, `user_id`, `points` JSON, `distance_km`, `started_at`, `finished_at` | — |
| `communities_community` | `id`, `name` (80), `description`, `cover`, `created_by_id` FK, `created_at` | **UNIQUE(lower(name))** — nome único sem diferenciar maiúsculas |
| `communities_membership` | `id`, `community_id`, `user_id`, `role` (`leader`\|`moderator`\|`member`), `joined_at` | **UNIQUE(community, user)**; **um único líder por comunidade** (índice parcial) |
| `communities_post` | `id`, `community_id`, `author_id`, `text` (≤2000), `image`, **`challenge_id`** FK nula (SET NULL), `created_at` | — |
| `communities_post_tagged` | `id`, `post_id`, `user_id` | **UNIQUE(post, user)** (M2M das pessoas marcadas) |
| `communities_postlike` | `id`, `post_id`, `user_id` | **UNIQUE(post, user)** |
| `communities_comment` | `id`, `post_id`, `author_id`, `text` (≤1000), `created_at` | **sem coluna de arquivo** (só texto) |
| `communities_challenge` | `id`, `community_id`, `name`, `description`, `metric` (`distance_km`\|`activity_count`\|`hours`), `goal` decimal, `starts_on`, `ends_on`, `created_by_id`, **`approved_by_id`** (nulo; preenchido quando nasceu de sugestão) | `CHECK(ends_on ≥ starts_on)`, `CHECK(goal > 0)` |
| `communities_challengesuggestion` | `id`, `community_id`, `suggested_by_id`, `name`, `description`, `metric`, `goal`, `starts_on`, `ends_on`, `status` (`pendente`\|`aprovada`\|`recusada`), `reject_reason`, `reviewed_by_id`, `reviewed_at`, `challenge_id` (1‑1, nulo), `created_at` | mesmas `CHECK` de datas e meta |
| `communities_challengeparticipation` | `id`, `challenge_id`, `user_id`, `joined_at` | **UNIQUE(challenge, user)** |
| `communities_challengeentry` | `id`, `challenge_id`, `user_id`, `value`, `note`, `date`, **`post_id`** (1‑1, nulo, CASCADE) | apagar a publicação apaga o registro; registros antigos (sem `post`) continuam contando |
| `chat_conversation` | `id`, `user_a_id`, `user_b_id`, `created_at` | **UNIQUE(user_a, user_b)** e `CHECK(user_a < user_b)` → uma conversa por par, não importa quem iniciou |
| `chat_message` | `id`, `conversation_id`, `sender_id`, `text` (≤1000), `created_at` | — |
| `chat_activitymessage` | `id`, `trail_id`, `sender_id`, `text` (≤1000), `created_at` | histórico preservado quando o chat é encerrado |
| `friends_friendrequest` | `id`, `from_user_id`, `to_user_id`, `status` (`pendente`\|`aceita`\|`recusada`\|`cancelada`), `created_at`, `responded_at` | **UNIQUE parcial**: uma solicitação pendente por par ordenado; `CHECK(from ≠ to)` |
| `friends_friendship` | `id`, `user_a_id`, `user_b_id`, `created_at` | **UNIQUE(user_a, user_b)** e `CHECK(user_a < user_b)` — uma amizade por par |
| `notifications_notification` | `id`, `user_id`, `actor_id`, `kind`, `data` JSON, `dedupe_key`, `count`, `read_at`, `created_at`, `updated_at` | **UNIQUE parcial (user, dedupe_key) enquanto `read_at` é nulo** — evita avisos duplicados da mesma ação |

```mermaid
erDiagram
    AUTH_USER ||--o| PROFILE : "tem foto"
    AUTH_USER ||--o{ TRAIL : "cria (guia)"
    AUTH_USER ||--o{ ENROLLMENT : "se inscreve"
    TRAIL ||--o{ ENROLLMENT : "recebe"
    COMMUNITY |o--o{ TRAIL : "atividades exclusivas"
    AUTH_USER ||--o{ MEMBERSHIP : "participa"
    COMMUNITY ||--o{ MEMBERSHIP : "tem"
    COMMUNITY ||--o{ POST : "feed"
    AUTH_USER ||--o{ POST : "escreve"
    POST ||--o{ POSTLIKE : "curtidas"
    POST ||--o{ COMMENT : "comentários"
    COMMUNITY ||--o{ CHALLENGE : "desafios"
    CHALLENGE ||--o{ PARTICIPATION : "participantes"
    CHALLENGE ||--o{ ENTRY : "registros de progresso"
    POST |o--o| ENTRY : "gera o registro"
    CHALLENGE |o--o{ POST : "publicações do desafio"
    COMMUNITY ||--o{ SUGGESTION : "sugestões"
    SUGGESTION |o--o| CHALLENGE : "se aprovada"
    ACTIVITYTYPE ||--o{ TRAIL : "tipo"
    TRAIL ||--o{ INVITATION : "convites"
    TRAIL ||--o{ ACTIVITYMESSAGE : "chat do grupo"
    AUTH_USER ||--o{ FRIENDREQUEST : "envia/recebe"
    AUTH_USER ||--o{ FRIENDSHIP : "user_a / user_b"
    AUTH_USER ||--o{ NOTIFICATION : "recebe"
    AUTH_USER ||--o{ CONVERSATION : "user_a / user_b"
    CONVERSATION ||--o{ MESSAGE : "mensagens"
    AUTH_USER ||--o{ TRACKRECORD : "registra"
    TRAIL ||--o{ TRACKRECORD : "possui"
```

**Integridade:** as duplicidades são impedidas **no banco** (constraints únicas) e também validadas na API (mensagens `409`/`400` amigáveis). Exclusões em cascata: apagar uma comunidade apaga publicações, desafios, participações e **atividades exclusivas dela** (com as inscrições); apagar um usuário apaga seus dados.

## 6. Models

- **Profile** (`users`) — foto de perfil. Criado quando o usuário envia a primeira foto; contas antigas continuam funcionando sem ele.
- **ActivityType** — categoria de atividade (tabela, não *enum*): novos tipos entram pelo admin/banco sem alterar código. **Trail** — atividade: `activity_type` (obrigatório), `custom_type_name` (só para o tipo "Outros"), `status`, `visibility`/`community`.
- **ActivityInvitation** — convite de um amigo para uma atividade (não inscreve ninguém).
- **Enrollment**, **TrackRecord** — inalterados (inscrição com status; trajeto GPS).
- **Community** — grupo; o criador recebe o papel de líder na mesma transação (`communities/services.create_community`).
- **Membership** — vínculo + papel. Papéis: líder (1), moderador, membro.
- **Post / PostLike / Comment** — feed. A foto do post é opcional; o comentário é só texto.
- **Challenge / ChallengeParticipation / ChallengeEntry** — desafios (ver regras na seção 10).
- **Conversation / Message** — conversas privadas. **ActivityMessage** — chat em grupo da atividade.
- **ChallengeSuggestion** — sugestão de desafio feita por um membro (pendente/aprovada/recusada).
- **FriendRequest / Friendship** (`friends`) — solicitações e amizades (par ordenado, como nas conversas).
- **Notification** (`notifications`) — aviso com tipo, dados e chave de deduplicação.

O ORM transforma essas classes em tabelas e consultas (`Trail.objects.filter(...)`). Regras que cruzam apps ficam em `services.py` (ex.: `trails.services.visible_trails`).

## 7. Migrations

Migrations descrevem mudanças na estrutura do banco e são aplicadas em ordem.

| App | Migration | O que faz |
|---|---|---|
| `trails` | `0001_initial` | Cria `Trail`, `Enrollment`, `TrackRecord` |
| `users` | `0001_initial` | Cria `Profile` |
| `communities` | `0001_initial` | Cria comunidade, membros, feed, desafios e suas constraints |
| `chat` | `0001_initial` | Cria `Conversation` e `Message` |
| `trails` | `0002_trail_community_trail_visibility_and_more` | Adiciona `visibility` (padrão `publica`), `community` e a constraint. **Preserva dados:** atividades existentes ficam públicas |
| `trails` | `0003_activity_types_status_invitations` | Cria `ActivityType` e **semeia os 10 tipos**; adiciona `activity_type`, `custom_type_name`, `status`; cria `ActivityInvitation`. **Preserva dados:** atividades existentes recebem o tipo "Trilha" (o organizador pode corrigir pela edição) e status `ativa` |
| `chat` | `0002_activity_messages` | Cria `ActivityMessage` |
| `communities` | `0002_posts_challenges_suggestions` | Adiciona `Post.challenge`, `Post.tagged`, `ChallengeEntry.post`, `Challenge.approved_by` e cria `ChallengeSuggestion`. Todos os campos novos são opcionais: dados existentes permanecem |
| `friends` | `0001_initial` | Cria `FriendRequest` e `Friendship` |
| `notifications` | `0001_initial` | Cria `Notification` |

```powershell
python manage.py migrate                  # aplica
python manage.py showmigrations           # estado
python manage.py makemigrations           # cria novas após mudar models
python manage.py makemigrations --check --dry-run   # confirma que não há pendências
```

## 8. API e rotas

Prefixo `/api`. JSON, exceto uploads (`multipart/form-data`). Escrita (POST/PUT/PATCH/DELETE) exige o cabeçalho `X-CSRFToken` (valor do cookie `csrftoken`, entregue ao abrir `/`). Erros: `400` validação (`{"campo": ["mensagem"]}` ou `{"detail": "..."}`), `403` sem login ou sem permissão, `404` não encontrado, `409` duplicidade/vagas, `415` tipo de conteúdo não aceito.

### Conta

| Método | Endpoint | Descrição | Autenticação |
|---|---|---|---|
| POST | /api/auth/register | Cria conta e inicia sessão | Não |
| POST | /api/auth/login | Inicia sessão | Não |
| POST | /api/auth/logout | Encerra sessão | Sim |
| GET | /api/auth/me | Usuário logado (`id, name, email, avatar_url`) | Sim |
| POST | /api/auth/avatar | Envia/substitui a foto (campo `avatar`; JPG/PNG/WEBP até 2 MB) | Sim |
| DELETE | /api/auth/avatar | Remove a foto | Sim |

### Atividades (`trails`)

| Método | Endpoint | Descrição | Autenticação |
|---|---|---|---|
| GET | /api/trails | Lista atividades **ativas e futuras** visíveis ao usuário (paginada). Filtros combináveis: `activity_type` (um ou mais *slugs* separados por vírgula; `400` se desconhecido), `city`, `state`, `difficulty`, `location`, `search`, `include_past` (inclui encerradas/passadas) | Não* |
| POST | /api/trails | Cria atividade (`activity_type` **obrigatório**, `custom_type_name` obrigatório se o tipo for "Outros", `visibility`, `community`) | Sim |
| GET | /api/activity-types | Tipos de atividade disponíveis | Não |
| GET | /api/trails/filter-options | Estados, cidades (par estado/cidade) e tipos **das atividades visíveis ao usuário** — alimenta os filtros | Não* |
| POST | /api/trails/:id/complete | Marca como realizada (só após o horário de início) | Sim, só o organizador |
| POST | /api/trails/:id/cancel | Cancela a atividade | Sim, só o organizador |
| GET | /api/trails/:id/invitable-friends | Meus amigos e se cada um pode ser convidado (`can_invite`, `reason`) | Sim |
| POST | /api/trails/:id/invitations | `{"user_id": 3}` convida um amigo (não inscreve) | Sim |
| GET | /api/trails/:id | Detalhe (`participants` só para o guia; `is_guide`, `is_enrolled`) | Não* |
| PATCH | /api/trails/:id | Edita (só atividades ativas) | Sim, só o criador |
| DELETE | /api/trails/:id | Exclui | Sim, só o criador |
| POST | /api/trails/:id/enroll | Inscreve-se | Sim |
| DELETE | /api/trails/:id/enroll | Cancela a própria inscrição | Sim |
| GET | /api/me/enrollments | Minhas inscrições | Sim |
| GET | /api/me/trails | Atividades que criei | Sim |
| GET/POST | /api/trails/:id/tracks | Meus trajetos GPS / registra trajeto | Sim |

Resposta de atividade: inclui `activity_type` (slug), `activity_type_name`, `custom_type_name`, `activity_label` (nome exibido: o texto livre quando o tipo é "Outros") e `status`; no detalhe, `can_chat` e `chat_closed_reason`.

\* Sem login só aparecem atividades **públicas**. Atividade exclusiva de comunidade responde `404` a quem não é membro (nem confirma que existe).

Exemplo — criar atividade exclusiva: `POST /api/trails`
```json
{"name":"Caminhada do clube","activity_type":"caminhada","difficulty":"facil","city":"BH","state":"MG",
 "starts_at":"2027-03-01T08:00:00-03:00","max_participants":5,
 "visibility":"comunidade","community":1}
```
→ `201` com `visibility:"comunidade"`, `community_name`, `organizer_in_community`, `organizer_communities`, `created_by:{id,name,avatar_url}`. Erros `400`: exclusiva sem comunidade, ou criador que não é membro dela. Para atividade pública a comunidade é ignorada.

O card mostra a tag **"Organizador de comunidade"** quando `organizer_in_community` é verdadeiro (atividade pública cujo criador está em alguma comunidade) e **"Exclusiva · nome"** quando a atividade é exclusiva.

### Comunidades

| Método | Endpoint | Descrição | Quem pode |
|---|---|---|---|
| GET | /api/communities?search=&mine=true | Pesquisa/lista (nome, descrição, capa, nº de membros, líder, `my_role`) | Logado |
| POST | /api/communities | Cria (multipart com `cover` opcional); criador vira líder | Logado |
| GET | /api/communities/:id | Informações da comunidade | Logado |
| PATCH / DELETE | /api/communities/:id | Edita / exclui | Líder |
| POST | /api/communities/:id/join | Entra como membro (`409` se já é) | Logado |
| DELETE | /api/communities/:id/membership | Sai (o líder não pode) | Membro |
| GET | /api/communities/:id/members | Integrantes com papel | Membro |
| PATCH | /api/communities/:id/members/:user_id | `{"role":"moderator"\|"member"}` | Líder |
| DELETE | /api/communities/:id/members/:user_id | Remove membro | Líder |
| GET | /api/communities/:id/posts | Feed (paginado, mais recentes primeiro) | Membro |
| POST | /api/communities/:id/posts | Publica (multipart: `text` e/ou `image` até 5 MB; opcionais `tagged` (ids de amigos que sejam membros), `challenge` + `challenge_value` para registrar participação em um desafio em andamento) | Membro (qualquer papel) |
| GET | /api/communities/:id/taggable-friends | Meus amigos que também são membros (podem ser marcados) | Membro |
| DELETE | /api/posts/:id | Exclui publicação | Autor ou líder |
| PUT / DELETE | /api/posts/:id/like | Curte / descurte (idempotente) | Membro |
| GET / POST | /api/posts/:id/comments | Lista / comenta (**somente JSON com `text`**) | Membro |
| DELETE | /api/comments/:id | Exclui comentário | Autor ou líder |
| GET | /api/communities/:id/challenges | Lista desafios | Membro |
| POST | /api/communities/:id/challenges | Cria desafio direto | Líder ou moderador |
| GET | /api/communities/:id/challenge-suggestions?status= | Sugestões: o líder vê todas; os demais, só as suas | Membro |
| POST | /api/communities/:id/challenge-suggestions | Sugere desafio (mesmos campos do desafio; fica `pendente`) | Membro |
| POST | /api/challenge-suggestions/:id/approve | Aprova: cria o desafio oficial (`created_by` = quem sugeriu, `approved_by` = líder) | **Só o líder** |
| POST | /api/challenge-suggestions/:id/reject | `{"reason": "..."}` (opcional) recusa | **Só o líder** |
| GET | /api/challenges/:id | Detalhe: meu progresso, andamento coletivo e de cada participante | Membro |
| PATCH / DELETE | /api/challenges/:id | Edita / exclui | Líder |
| POST | /api/challenges/:id/join | Participa do desafio (`409` se já participa) | Membro |
| GET | /api/challenges/:id/posts | Publicações que registraram participação no desafio | Membro |

Exemplo — criar desafio: `POST /api/communities/1/challenges`
```json
{"name":"30 km em janeiro","description":"Trilhas","metric":"distance_km","goal":"30",
 "starts_on":"2027-01-01","ends_on":"2027-01-31"}
```
→ `201` com `unit:"km"`, `status:"agendado"|"em_andamento"|"encerrado"`, `hashtag` (ex.: `#30KmEmJaneiro`, derivada do nome), `participant_count`, `is_participant`, `my_progress`, `my_percent`.

Exemplo — registrar participação por publicação: `POST /api/communities/1/posts` (multipart)
```
text=Corri hoje!   challenge=3   challenge_value=5,5   tagged=7   image=<arquivo>
```
→ `201`; a publicação traz `challenge:{id,name,hashtag,unit,value}` e `tagged:[{id,name,avatar_url}]`. Erros `400` (valor inválido, desafio de outra comunidade, ainda não iniciado/encerrado, marcado que não é amigo ou não é membro) e `409` (mesmo valor registrado há menos de 2 minutos).

### Amigos

| Método | Endpoint | Descrição | Autenticação |
|---|---|---|---|
| GET | /api/users/search?q= | Busca por nome (parcial) ou **e-mail completo**; mínimo de 2 letras; até 20; sem você mesmo; devolve `id, name, avatar_url, relation` — **nunca o e-mail** | Sim |
| GET | /api/users/:id | Perfil mínimo: nome, foto, `relation` (`none`\|`request_sent`\|`request_received`\|`friend`) e `can_message` | Sim |
| GET | /api/friends | Meus amigos | Sim |
| DELETE | /api/friends/:user_id | Desfaz a amizade | Sim |
| GET | /api/friends/requests?direction=received\|sent | Solicitações pendentes | Sim |
| POST | /api/friends/requests | `{"user_id": 3}` envia solicitação (`400` para si mesmo, `409` se já são amigos/já há solicitação em qualquer sentido) | Sim |
| POST | /api/friends/requests/:id/accept\|decline | Só o **destinatário** responde (`404` para terceiros; `409` se já respondida) | Sim |
| POST | /api/friends/requests/:id/cancel | Só o remetente cancela | Sim |

### Notificações

| Método | Endpoint | Descrição | Autenticação |
|---|---|---|---|
| GET | /api/notifications?unread=true | Meus avisos (`text`, `target`, `actor`, `read`, `count`) | Sim |
| GET | /api/notifications/unread-count | `{"count": n}` | Sim |
| POST | /api/notifications/:id/read | Marca um como lido (só o dono) | Sim |
| POST | /api/notifications/read-all | Marca todos como lidos | Sim |

`target` indica para onde o aviso leva: `{"screen":"friends"}`, `{"screen":"trail","trail_id"}`, `{"screen":"conversation","conversation_id"}`, `{"screen":"activity_chat","trail_id"}` ou `{"screen":"community","community_id","section"}`.

### Chat individual e chat das atividades

| Método | Endpoint | Descrição | Autenticação |
|---|---|---|---|
| GET | /api/chat/conversations | Minhas conversas (outro usuário + última mensagem) | Sim |
| POST | /api/chat/conversations | `{"user_id": 3}` — abre a conversa **ou devolve a existente** (`201` nova / `200` existente) | Sim |
| GET | /api/chat/conversations/:id/messages | Histórico (últimas 100); `?after=<id>` devolve só as novas | Só participantes |
| POST | /api/chat/conversations/:id/messages | `{"text": "..."}` envia | Só participantes |
| GET | /api/chat/activities | Chats das atividades em que sou organizador ou inscrito (com `closed`, `closed_reason`, última mensagem) | Sim |
| GET | /api/chat/activities/:trail_id | Informações da atividade e participantes do chat | Organizador ou inscrito |
| GET | /api/chat/activities/:trail_id/messages?after= | Histórico (continua disponível após o encerramento) | Organizador ou inscrito |
| POST | /api/chat/activities/:trail_id/messages | `{"text": "..."}` envia; **`409` se o chat estiver encerrado** | Organizador ou inscrito |

Os exemplos refletem execuções reais da API (testes e teste manual).

## 9. Autenticação e permissões

- **Cadastro/login:** como antes — senha com hash, sessão por cookie, CSRF em escritas. `/api/auth/me` retoma a sessão.
- **Padrão de permissão:** DRF `IsAuthenticatedOrReadOnly`; todas as rotas de comunidades, chat e `/me/*` exigem login (`IsAuthenticated`).
- **Papéis (sempre verificados no backend):**

| Ação | Líder | Moderador | Membro | Não membro |
|---|:-:|:-:|:-:|:-:|
| Ver feed, desafios e integrantes | ✔ | ✔ | ✔ | ✘ (403) |
| Publicar, curtir, comentar | ✔ | ✔ | ✔ | ✘ |
| Participar de desafios | ✔ | ✔ | ✔ | ✘ |
| Criar desafio direto | ✔ | ✔ | ✘ | ✘ |
| Sugerir desafio | ✔ | ✔ | ✔ | ✘ |
| **Aprovar / recusar sugestão** | ✔ | **✘** | ✘ | ✘ |
| Marcar amigos em publicação | ✔ | ✔ | ✔ (só amigos membros) | ✘ |
| Editar / excluir desafio | ✔ | ✘ | ✘ | ✘ |
| Nomear/remover moderador, remover membro | ✔ | ✘ | ✘ | ✘ |
| Editar / excluir comunidade | ✔ | ✘ | ✘ | ✘ |
| Excluir publicação/comentário de outra pessoa | ✔ | ✘ | ✘ | ✘ |
| Excluir a própria publicação/comentário | ✔ | ✔ | ✔ | — |

- **Atividades:** só o criador edita/exclui e marca como realizada/cancela; o chat é acessível só a organizador e inscritos ativos que ainda enxerguem a atividade (em exclusiva: apenas membros da comunidade); exclusivas só aparecem a membros; inscrição também é bloqueada para não membros.
- **Privacidade:** outras pessoas veem apenas nome e foto (nunca e-mail); conversas e trajetos GPS só aparecem aos próprios participantes (terceiros recebem `404`).

## 10. Regras de negócio

**Atividades e inscrições** (mantidas): inscrição duplicada `409`; limite de vagas sob concorrência; não inscreve/cancela após o início; cancelar preserva histórico e reinscrever reativa. Novas:
- Exclusiva exige comunidade da qual o criador seja membro; pública não tem comunidade.
- Quem já está inscrito e **sai** da comunidade ainda pode cancelar sua inscrição.
- Não é possível reduzir as vagas abaixo do número de inscritos.
- Ao excluir uma comunidade, suas atividades exclusivas (e inscrições) são excluídas.

**Comunidades:** nome único (sem diferenciar caixa); entrada livre; o líder não pode sair nem ser removido (exclua a comunidade para encerrá-la); uma pessoa tem no máximo um vínculo por comunidade.

**Feed:** post precisa de texto ou foto; comentários só de texto (o endpoint rejeita `multipart` com `415`); curtida única por usuário (idempotente).

**Desafios** — o progresso de cada participante é a soma de:
1. **Registros automáticos da plataforma**, conforme o tipo de meta, dentro do período do desafio:
   - `distance_km`: soma dos trajetos GPS do usuário (`TrackRecord`);
   - `hours`: duração (fim − início) dos trajetos que têm horários;
   - `activity_count`: atividades já realizadas em que o usuário estava inscrito.
2. **Registros por publicação** (`ChallengeEntry`): o botão **"Registrar participação"** abre o formulário de publicação com o desafio pré-identificado (chip com a hashtag, só visual) e o campo de valor realizado. Ao publicar, uma única transação cria a publicação (`Post.challenge`) **e** o registro (`ChallengeEntry.post`) e inscreve a pessoa no desafio se ainda não participava. O vínculo é uma relação real no banco — não depende de hashtag digitada. Validações por unidade: distância `0 < v ≤ 500 km`; horas `0 < v ≤ 24`; atividades: inteiro de 1 a 20 por registro. O desafio precisa ser da mesma comunidade e estar em andamento; o mesmo valor do mesmo usuário nos últimos 2 minutos é rejeitado (`409`) para evitar duplicidade por clique repetido. Excluir a publicação desfaz o registro; excluir o desafio mantém a publicação no feed; a publicação permanece após o encerramento. O formulário manual antigo foi removido, mas registros manuais já existentes continuam sendo somados.

`status` é calculado pelas datas (agendado / em andamento / encerrado). O tipo de meta não muda após a criação. **Novos formatos** de desafio: adicionar uma função em `communities/progress.py` (`METRICS`) e a opção em `Challenge.Metric`. O andamento coletivo (soma e ranking dos participantes) é visível a todos os membros — é assim que moderadores e líder acompanham a participação.

**Tipos e filtros:** o tipo é obrigatório; "Outros" exige um nome livre (descartado nos demais tipos). Os filtros por estado, cidade e tipo são combináveis entre si e com a busca por texto e sempre respeitam a visibilidade (atividade exclusiva só aparece a membros). As opções dos filtros vêm de `GET /api/trails/filter-options`, calculadas sobre o que o usuário realmente pode ver.

**Status da atividade:** `ativa` → `realizada` (só depois do horário de início) ou `cancelada`. Atividade encerrada não aceita novas inscrições nem edição e some da listagem padrão (aparece em `include_past`, no histórico e no chat como "Encerrado").

**Chat da atividade:** acesso automático para o organizador e para quem está inscrito (cancelar a inscrição, ou sair da comunidade no caso de exclusiva, remove o acesso). O chat é **encerrado** — nenhuma nova mensagem (`409`) — quando a atividade é cancelada, é marcada como realizada ou passam **24 h do início** (constante `CHAT_OPEN_HOURS_AFTER_START`). Mensagens, participantes e inscrições são preservados e o histórico continua legível.

**Amizades:** a amizade só nasce quando o destinatário aceita. Não existe solicitação para si mesmo, nem duplicada (nenhum sentido), nem entre quem já é amigo. Desfazer a amizade remove o vínculo; uma nova solicitação pode ser feita depois. A busca por e-mail só funciona com o endereço completo e nunca devolve o e-mail.

**Convites para atividades:** só para amigos; atividade pública aceita qualquer amigo; exclusiva só amigos que também sejam membros (validado no backend, `403` caso contrário). Não convida a si mesmo, quem já está inscrito (`409`) nem repete convite (`409`). **O convite apenas avisa** — a inscrição continua manual e sujeita às mesmas regras (vagas, visibilidade).

**Marcação em publicações:** só amigos do autor **e** membros da comunidade (senão `400` e nada é salvo). A pessoa marcada é notificada.

**Sugestões de desafio:** qualquer membro sugere; só o **líder** aprova ou recusa (moderador não). Aprovar cria o desafio na mesma transação (`created_by` = quem sugeriu, `approved_by` = líder) e não é possível se o período já terminou; decisão repetida retorna `409`. Quem sugeriu acompanha o status (Pendente/Aprovada/Recusada, com o motivo da recusa) e é notificado.

**Chat individual:** só inicia conversa **nova** com **amigos** ou com quem divide ao menos uma comunidade com você (evita mensagens a desconhecidos); conversa já existente continua acessível. Não conversa consigo mesmo. A conversa é única por par. O frontend atualiza por consulta a cada 4 s (**não é tempo real**).

**Imagens:** JPG, PNG ou WEBP; foto de perfil até 2 MB; capa e fotos do feed até 5 MB; o conteúdo é verificado pelo Pillow (renomear um arquivo não engana); arquivos são salvos com nome aleatório.

## 11. Integração com o frontend

Scripts em `core/static/`: `script.js` (utilitários `api()`, `el()`, `toast()`, `avatarEl()`; login; Explorar e filtros; perfil), `communities.js`, `chat.js`, `social.js` (amigos, perfil de outras pessoas, convites e notificações). `API = '/api'` é a única configuração de conexão. `api()` envia JSON ou `FormData`, inclui `X-CSRFToken` e `credentials: 'same-origin'`; `errorText()` converte erros do DRF em mensagens (formulários e *toasts*). Dados de usuários entram na página via `textContent`/`createElement` (evita XSS).

Telas e ações conectadas:
- **Início:** fundo azul em tela cheia. *Causa do bug:* o `#app` reserva espaço para a barra de navegação (`padding`), deixando uma faixa clara do `body` visível. Enquanto o usuário não está logado, o `body` recebe a classe `is-guest`, que zera esse espaço e coloca o gradiente no próprio `body` (100% da largura e altura, inclusive `100dvh` em celulares).
- **Explorar:** filtros de estado, cidade (dependente do estado) e tipo, combináveis, com botão **Limpar filtros**; botão **Nova atividade**; formulário com **tipo de atividade** (e nome livre em "Outros") e visibilidade (pública/exclusiva + escolha da comunidade); editar/excluir pelo detalhe (só criador); tags "Exclusiva" e "Organizador de comunidade".
- **Comunidades:** abas *Minhas/Descobrir*, pesquisa, criar, entrar, sair, página da comunidade (Feed · Desafios · Integrantes), modal de perfil do membro com **Enviar mensagem**.
- **Chat:** abas **Conversas**, **Atividades** (chats em grupo, com marca "Encerrado") e **Amigos** (busca, solicitações recebidas/enviadas, lista). A sala da atividade tem botão "Ver atividade" e, se encerrada, aviso e campo de envio bloqueado.
- **Detalhe da atividade:** tipo, status, **Chat da atividade**, **Convidar amigos**, e para o organizador **Marcar como realizada** / **Cancelar atividade**.
- **Desafios:** "Sugerir desafio" (membros), área de sugestões (líder: aprovar/recusar com motivo; demais: status das próprias), **Registrar participação** (abre o feed com o desafio pré-identificado), lista de publicações do desafio.
- **Feed:** marcar amigos, chip do desafio e valor nas publicações; toque na foto/nome do autor de publicação ou comentário abre o perfil com **Enviar mensagem** (quando permitido) e ações de amizade.
- **Notificações:** um único componente (sino + painel + contador, consulta a cada 15 s), com os mesmos dados da API em qualquer tela. No **celular** o sino fica no canto superior direito; no **desktop** (≥ 768 px, onde a barra de navegação ocupa o topo) vira um botão flutuante no **canto inferior direito**, e o painel abre como janelinha acima dele (clicar fora fecha). O `#app` reserva espaço no rodapé para o botão não cobrir o fim das páginas, e a sala de chat deixa uma folga ao lado do botão Enviar em larguras de 768–930 px.
- **Detalhe da atividade:** as ações ficam em grades com largura/altura iguais e o mesmo espaçamento; as ações do criador (Editar, Marcar como realizada, Cancelar, Excluir) aparecem em grupo separado por uma linha e só para ele.
- **Perfil:** seção **Amigos** com botão Conversar.
- **Perfil:** novo layout (cartão com foto + menu), envio/remoção de foto.
- Fotos de perfil aparecem em atividades, feed, comentários, integrantes, ranking dos desafios e conversas.

Alterações anteriores mantidas (cards fictícios removidos, "Esqueci minha senha" removido por não haver envio de e-mail). A aba "Comunidade" (placeholder) virou **Comunidades** e a aba **Chat** deixou de ser placeholder. O `style.css` ganhou um bloco de estilos no final; os estilos antigos permanecem.

## 12. Testes

`python manage.py test` — **167 testes, todos passando** na última execução.

| Área | O que é verificado |
|---|---|
| Conta | cadastro, e-mail duplicado, senha fraca, login/logout/me |
| Foto de perfil | envio, substituição, remoção, formato inválido (GIF), arquivo falso, arquivo grande, exige login |
| Atividades | criação/validações/filtros/detalhe, edição e exclusão só pelo criador, inscrição duplicada, vagas, cancelamento, 404, 403, trajetos |
| Visibilidade | exclusiva exige comunidade e membro; pública ignora comunidade; exclusiva invisível (404) a quem não é membro, inclusive inscrição; tag de organizador; quem saiu ainda cancela |
| Comunidades | líder automático, nome duplicado, capa válida/inválida, pesquisa, entrada duplicada, edição/exclusão só do líder, integrantes só para membros, promover/remover, sair |
| Feed | publicar com foto (todos os papéis), bloqueio a não membros, post vazio/arquivo inválido, curtida sem duplicar, comentário só texto (`415` com arquivo), exclusão por autor/líder |
| Desafios | criação (líder/moderador), validações, edição/exclusão só do líder, acesso só de membros, participação sem duplicar, progresso manual e automático (GPS), registro inválido, apagar o próprio registro |
| Chat | conversa única por par (qualquer lado inicia), bloqueio sem comunidade/amizade, mensagens, `after=`, terceiros recebem 404; conversa entre amigos |
| Tipos e filtros | tipos padrão, novo tipo sem alterar código, tipo obrigatório/inválido, "Outros" com nome livre, filtros combinados (estado + cidade + tipo), filtros respeitando visibilidade, opções reais dos filtros |
| Status e convites | cancelar/realizar só pelo organizador, "realizada" só após o início, inscrição bloqueada, edição bloqueada; convite a amigo (pública), só amigos membros (exclusiva), não-amigo/si mesmo/duplicado/já inscrito, convite não inscreve |
| Chat de atividade | acesso de organizador e inscritos, perda de acesso ao cancelar inscrição ou sair da comunidade (exclusiva), terceiros `404`, encerramento (cancelada/realizada/24 h) bloqueia envio e preserva histórico, lista com "encerrado", notificações agregadas |
| Amizades | busca por nome/e-mail exato sem expor e-mail, solicitação aceita/recusada/cancelada, duplicidade e auto-solicitação, só o destinatário responde, desfazer, `can_message` |
| Sugestões | membro sugere, só líder aprova/recusa (moderador `403`), criador/aprovador registrados, motivo da recusa, decisão repetida `409`, visibilidade das sugestões, notificações |
| Progresso por publicação | vínculo real post↔desafio, valor por unidade (zero, negativo, texto, acima do máximo, decimal em atividades), duplicidade, desafio de outra comunidade/encerrado/futuro, auto-participação, excluir post desfaz progresso, excluir desafio mantém post, registros antigos contam, lista de publicações do desafio |
| Marcações e notificações | marcar só amigos membros, deduplicação e agregação, leitura ao abrir, só o dono lê/marca |

Também foi feito um **teste de fluxo do frontend** (fora do repositório): os scripts reais foram executados em um DOM simulado (jsdom) contra o servidor real, com quatro usuários — criação de atividades com tipo e "Outros", filtros combinados e limpar, busca/solicitação/aceite de amizade com notificações (contador e redirecionamento), amigos no perfil, convite (sem inscrição automática), inscrição, chat da atividade (envio, lista, informações, terceiro sem acesso), cancelamento com chat encerrado e histórico preservado, sugestão de desafio (pendente → aprovada e → recusada com motivo), registro de participação por publicação com hashtag, valor, amigo marcado, bloqueio de duplicidade e de valor inválido, publicações na página do desafio, e abertura de perfil a partir do feed/comentário com conversa. Resultado: 28 verificações e todas as esperas concluídas, sem erros de JavaScript e sem erros 500 no servidor. A versão anterior desse teste (22 verificações, fluxo de comunidades/chat/atividade exclusiva) foi executada no pacote anterior; o formulário manual de progresso que ela exercitava foi removido nesta versão.

**Limitações:** o chat usa consulta periódica (4 s) e as notificações 15 s — não há tempo real; não houve teste em navegador real — **layout, responsividade, aparência da correção do fundo azul e o seletor de arquivos (upload de foto) não foram verificados visualmente**; recomenda-se testar manualmente (celular e computador) antes da apresentação. O upload de imagens foi coberto por testes da API, não pela interface. Não há testes de carga.

## 13. Instalação e execução local (Windows)

Pré-requisito: Python 3.12+ (`py --version`).
```powershell
git clone <url-do-repositorio>; cd projeto-movimente-se
py -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate            # cria/atualiza db.sqlite3 (preserva dados existentes)
python manage.py createsuperuser    # opcional, para /admin/
python manage.py runserver
```
Endereço: http://127.0.0.1:8000/ (app e API; admin em `/admin/`). Imagens enviadas ficam em `media/` (servidas pelo Django em desenvolvimento). Variáveis opcionais (`.env.example`): `DJANGO_SECRET_KEY`, `DJANGO_DEBUG`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_DB_PATH` (definidas no ambiente do sistema; o projeto não lê o arquivo `.env` sozinho).

> Ao atualizar de uma versão anterior, apenas rode `python manage.py migrate` e `pip install -r requirements.txt`. As migrations preservam os dados existentes (testado em uma cópia de um banco real do projeto: usuários, atividades, inscrições, comunidades, publicações e mensagens permaneceram; atividades antigas receberam o tipo "Trilha", que o organizador pode corrigir editando).

## 14. Segurança e boas práticas

Implementado: hash de senha, validação de senha, CSRF, permissões por objeto e por papel **no backend**, `SECRET_KEY`/`DEBUG`/`ALLOWED_HOSTS` por variável de ambiente, e-mail nunca exposto a terceiros, validação real de imagens (formato e tamanho) com nomes de arquivo aleatórios, recursos privados respondendo `404` a quem não participa, comentários sem upload.
Limitações: sem limite de tentativas de login; sem verificação de e-mail nem recuperação de senha; imagens não são redimensionadas; não há denúncia/moderação de conteúdo além do líder poder apagar publicações e comentários; os arquivos em `media/` são públicos para quem souber a URL (que é aleatória). **Em produção, defina `DJANGO_SECRET_KEY` e `DJANGO_DEBUG=False`.** (A chave de desenvolvimento antiga ainda consta no histórico do git; basta não reutilizá-la.)

## 15. Possíveis melhorias futuras

Recuperação de senha por e-mail; notificações por e-mail/push; contador de mensagens não lidas por conversa; transferir a liderança; banir/bloquear usuários; denúncia de conteúdo; contador de mensagens não lidas e conversa em tempo real (WebSocket); registrar trajetos GPS pela interface (hoje o progresso de distância é automático só se houver trajetos enviados pela API, ou manual); redimensionar imagens; filtro por raio de distância; testes automatizados de interface; mover o projeto para `backend/`.

## 16. Hospedagem gratuita

**Recomendação: [PythonAnywhere](https://www.pythonanywhere.com/) (plano gratuito "Beginner").** Um único serviço hospeda Django, arquivos estáticos, uploads e o SQLite, e o disco é **persistente** (diferente de plataformas de disco efêmero, onde o SQLite e as fotos seriam perdidos). Como o frontend é servido pelo Django, não há segundo serviço nem CORS.

Comparação: Render/Railway/Fly gratuitos têm disco efêmero ou exigem cartão/planos limitados — exigiriam trocar SQLite por banco externo e usar armazenamento de arquivos externo; Vercel/Netlify servem só frontend estático. Verifique condições atuais em https://help.pythonanywhere.com/pages/FreeAccountsFeatures/ — as regras mudam.

**Limites do plano gratuito** (pesquisa em dez/2026; confirme no site): ~512 MiB de disco (**fotos enviadas consomem esse espaço**), 1 aplicação web, CPU limitada por dia, endereço `usuario.pythonanywhere.com`, saída de rede restrita, e a aplicação gratuita **expira se não for renovada periodicamente** (cerca de 1 mês) — renove no painel antes da apresentação.

**Passos:**
1. Publique o repositório no GitHub (público, após revisar que não há segredos).
2. Crie a conta gratuita em pythonanywhere.com.
3. Console *Bash*: `git clone <url> && cd projeto-movimente-se && python3 -m venv venv && source venv/bin/activate && pip install -r requirements.txt && python manage.py migrate && python manage.py collectstatic` (o `collectstatic` copia os estáticos para `staticfiles/`, definido em `STATIC_ROOT`).
4. Aba **Web** → *Add a new web app* → *Manual configuration* (mesma versão de Python do venv). Informe o *virtualenv* (`.../venv`).
5. Edite o arquivo WSGI: adicione o caminho do projeto ao `sys.path`, defina `os.environ['DJANGO_SETTINGS_MODULE']='config.settings'`, `DJANGO_SECRET_KEY` (valor longo e aleatório), `DJANGO_DEBUG='False'`, `DJANGO_ALLOWED_HOSTS='usuario.pythonanywhere.com'` e use `get_wsgi_application()`.
6. Em *Static files* (aba Web) crie **dois** mapeamentos: `/static/` → pasta `staticfiles/` do projeto e **`/media/` → pasta `media/` do projeto** (sem isso as fotos não aparecem com `DEBUG=False`). Clique **Reload**.
7. Conexão frontend↔backend: automática (mesma origem, `API = '/api'`).

> Este roteiro **não foi executado** (nenhuma implantação foi feita); siga-o e ajuste conforme a interface atual do serviço.

**Open source:** o repositório não possui licença. Recomenda-se a **MIT** (permissiva: qualquer pessoa pode usar, copiar e modificar, mantendo o aviso de copyright, sem garantias), adequada a projeto acadêmico. Não foi aplicada: a escolha cabe aos autores.
