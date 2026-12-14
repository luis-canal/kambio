# Kambio

Sistema de gestão para revendas de veículos. O projeto está em desenvolvimento e atualmente utiliza Django no backend para administrar marcas, modelos e veículos em estoque.

## Funcionalidades atuais

- Cadastro de marcas de veículos.
- Cadastro de modelos associados a marcas.
- Cadastro de veículos com identificação, características, aquisição e situação.
- Validação de dados únicos e formatos de placa, chassi e RENAVAM.
- Interface administrativa do Django.
- Banco de dados SQLite em ambiente local.

## Tecnologias

- Python 3.12
- Django 6.1
- Django REST Framework
- django-filter
- django-cors-headers
- SQLite

## Estrutura do projeto

```text
kambio/
├── backend/
│   ├── core/                 # Configuração principal do Django
│   ├── accounts/             # Usuários, sessões e permissões
│   ├── auditoria/            # Trilha de auditoria
│   ├── estoque/              # Aplicação de marcas, modelos e veículos
│   │   ├── migrations/       # Migrações do banco de dados
│   │   ├── api/              # Endpoints REST, filtros e serializers
│   │   ├── admin.py          # Configuração do Django Admin
│   │   └── models.py         # Modelos do domínio
│   ├── db.sqlite3            # Banco local
│   └── requirements.txt      # Dependências Python
├── API.md                    # Documentação da API
└── README.md
```

## Pré-requisitos

- Python 3.12 ou superior
- `pip`
- Ambiente virtual Python

## Configuração local

Entre na pasta do backend e crie o ambiente virtual:

```bash
cd backend
python3.12 -m venv .venv
```

Ative o ambiente virtual:

```bash
# Linux/macOS
source .venv/bin/activate

# Windows (PowerShell)
.venv\Scripts\Activate.ps1
```

Instale as dependências:

```bash
pip install -r requirements.txt
```

Em um banco novo, crie as tabelas:

```bash
python manage.py migrate
```

Se estiver atualizando um banco local criado antes da adoção do usuário customizado, faça uma cópia de segurança e execute a migração de compatibilidade antes de `migrate`:

```bash
python manage.py prepare_existing_auth_users
python manage.py migrate
```

O comando preserva os usuários existentes e os registros do Django Admin.

Crie um usuário administrador:

```bash
python manage.py createsuperuser
```

Inicie o servidor de desenvolvimento:

```bash
python manage.py runserver
```

A aplicação ficará disponível em `http://127.0.0.1:8000/`.
O endereço raiz redireciona para o Django Admin em `/admin/`.

## Django Admin

Acesse `http://127.0.0.1:8000/admin/` e autentique-se com o usuário criado pelo comando `createsuperuser`.

O painel permite administrar:

- Marcas
- Modelos
- Veículos
- Funcionários e grupos de permissões
- Registros de auditoria (somente leitura)

## API

A API REST está disponível sob `/api/v1/`. Os recursos atuais incluem marcas, modelos, veículos e autenticação por sessão. A documentação de endpoints, permissões, filtros, paginação e formato de erros está em [API.md](./API.md).

Funcionários usam o modelo de usuário do Django com identificador UUID. As permissões são atribuídas pelos grupos `ADMINISTRADOR` e `FUNCIONÁRIO`; operações que alteram preço anunciado ou situação de veículo exigem permissões específicas.

As alterações feitas pela API e pelo Django Admin geram registros de auditoria com responsável, ação, entidade, data/hora e valores alterados. Senhas não são registradas.

## Regras principais

- O nome de uma marca não pode se repetir, independentemente das letras maiúsculas ou minúsculas.
- Um nome de modelo não pode se repetir dentro da mesma marca.
- Placa, chassi e RENAVAM devem ser únicos.
- Marcas e modelos usados por veículos não podem ser excluídos enquanto estiverem associados a um veículo.
- A placa deve seguir os padrões `ABC1234` ou `ABC1D23`.
- O chassi deve conter 17 caracteres válidos, sem as letras I, O e Q.
- O RENAVAM deve conter 11 dígitos.
- Se o veículo estiver vendido, a data e o valor da venda são obrigatórios.

## Comandos úteis

```bash
# Validar a configuração do projeto
python manage.py check

# Criar novas migrações após alterar os modelos
python manage.py makemigrations

# Aplicar migrações pendentes
python manage.py migrate

# Abrir o shell interativo do Django
python manage.py shell

# Executar os testes
python manage.py test

# Preparar um banco existente que ainda usa o usuário padrão do Django
python manage.py prepare_existing_auth_users
```
