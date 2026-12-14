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
- django-cors-headers
- SQLite

## Estrutura do projeto

```text
kambio/
├── backend/
│   ├── core/                 # Configuração principal do Django
│   ├── estoque/              # Aplicação de marcas, modelos e veículos
│   │   ├── migrations/       # Migrações do banco de dados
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

Crie ou atualize as tabelas do banco:

```bash
python manage.py migrate
```

Crie um usuário administrador:

```bash
python manage.py createsuperuser
```

Inicie o servidor de desenvolvimento:

```bash
python manage.py runserver
```

A aplicação ficará disponível em `http://127.0.0.1:8000/`.

## Django Admin

Acesse `http://127.0.0.1:8000/admin/` e autentique-se com o usuário criado pelo comando `createsuperuser`.

O painel permite administrar:

- Marcas
- Modelos
- Veículos

## API

Os endpoints REST ainda não foram implementados. O projeto já contém Django REST Framework e a documentação de evolução da API está disponível em [API.md](./API.md).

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
```
