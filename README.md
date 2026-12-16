# Projeto Movimente-se

Plataforma de atividades físicas gratuitas ao ar livre: guias publicam atividades (trilhas, caminhadas etc.) em locais públicos e outras pessoas se inscrevem. Projeto de extensão com backend em **Python / Django REST Framework** e banco **SQLite**.

O frontend (HTML/CSS/JS) é servido pelo próprio Django e conversa com a API em `/api/`.

Funcionalidades: cadastro/login com foto de perfil; atividades por tipo (públicas ou exclusivas de comunidade) com filtros por estado, cidade e tipo, inscrição e chat em grupo; comunidades (líder, moderadores e membros) com feed, desafios coletivos (progresso registrado por publicações) e sugestões de desafio aprovadas pelo líder; amizades, convites para atividades, chat individual e notificações.

## Executar localmente (Windows, PowerShell)

```powershell
py -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Abra http://127.0.0.1:8000/ e crie uma conta. Painel administrativo (opcional): `python manage.py createsuperuser` e acesse `/admin/`.

Ao atualizar de uma versão anterior: `pip install -r requirements.txt` e `python manage.py migrate` (as migrations preservam os dados; atividades antigas recebem o tipo "Trilha"). Fotos enviadas ficam na pasta `media/` (não versionada).

Testes: `python manage.py test`

Variáveis de ambiente opcionais: veja `.env.example`.

## Documentação

Documentação técnica completa (arquitetura, banco, API, testes, hospedagem gratuita): [`docs/DOCUMENTACAO.md`](docs/DOCUMENTACAO.md).

Para contribuir: [`CONTRIBUTING.md`](CONTRIBUTING.md).
