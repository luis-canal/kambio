# Kambio

Sistema de gestão para revendas de veículos. O projeto está em desenvolvimento e utiliza Django no backend para administrar clientes e veículos em estoque.

## Funcionalidades atuais

- Cadastro de marcas de veículos.
- Cadastro de modelos associados a marcas.
- Cadastro de veículos com identificação, características, aquisição e situação.
- Cadastro e acompanhamento de clientes, contatos e histórico de interações.
- Títulos financeiros a pagar/receber, parcelamento e baixas parciais.
- Contas financeiras, transferências internas, fluxo de caixa e resultado por veículo.
- Validação de dados únicos e formatos de placa, chassi e RENAVAM.
- Interface administrativa do Django.
- Relatórios de estoque em PDF, com filtros por query string.
- Banco de dados SQLite em ambiente local.

## Tecnologias

- Python 3.12
- Django 6.1
- Django REST Framework
- django-filter
- WeasyPrint
- django-cors-headers
- SQLite

## Estrutura do projeto

```text
kambio/
├── backend/
│   ├── core/                 # Configuração principal do Django
│   ├── accounts/             # Usuários, sessões e permissões
│   ├── auditoria/            # Trilha de auditoria
│   ├── clientes/             # Clientes, contatos, perfis e interações
│   │   ├── api/              # Endpoints REST, filtros e serializers
│   │   ├── migrations/       # Migrações do banco de dados
│   │   ├── admin.py          # Configuração do Django Admin
│   │   └── models.py         # Modelos do domínio
│   ├── estoque/              # Marcas, modelos e veículos
│   │   ├── api/              # Endpoints REST, filtros e serializers
│   │   ├── migrations/       # Migrações do banco de dados
│   │   ├── admin.py          # Configuração do Django Admin
│   │   └── models.py         # Modelos do domínio
│   ├── financeiro/           # Títulos, parcelas, caixa e integrações financeiras
│   ├── relatorios/           # Relatórios HTML/PDF de estoque e financeiro
│   │   ├── services/         # Consultas de estoque e motor PDF
│   │   ├── templates/        # Templates dos relatórios
│   │   └── static/           # CSS para PDF
│   ├── db.sqlite3            # Banco local
│   └── requirements.txt      # Dependências Python
├── API.md                    # Documentação da API e dos relatórios
└── README.md
```

## Pré-requisitos

- Python 3.12 ou superior
- `pip`
- Ambiente virtual Python

## Dependências de sistema do PDF (Debian/Ubuntu)

O WeasyPrint precisa das bibliotecas nativas Pango e HarfBuzz para renderizar os PDFs. Instale-as no sistema operacional:

```bash
sudo apt-get update
sudo apt-get install -y libpango-1.0-0 libharfbuzz0b libpangoft2-1.0-0
```

## Configuração local

Entre na pasta do backend e crie o ambiente virtual:

```bash
cd backend
python3.12 -m venv .venv
```

Ative o ambiente virtual, se desejar:

```bash
# Linux/macOS
source .venv/bin/activate

# Windows (PowerShell)
.venv\Scripts\Activate.ps1
```

Instale as dependências:

```bash
./.venv/bin/pip install -r requirements.txt
```

Os comandos Django abaixo usam diretamente o executável do ambiente virtual. Em um banco novo, crie as tabelas:

```bash
./.venv/bin/python manage.py migrate
```

Se estiver atualizando um banco local criado antes da adoção do usuário customizado, faça uma cópia de segurança e execute a migração de compatibilidade antes de `migrate`:

```bash
./.venv/bin/python manage.py prepare_existing_auth_users
./.venv/bin/python manage.py migrate
```

O comando preserva os usuários existentes e os registros do Django Admin.

Crie um usuário administrador:

```bash
./.venv/bin/python manage.py createsuperuser
```

Inicie o servidor de desenvolvimento:

```bash
./.venv/bin/python manage.py runserver
```

A aplicação ficará disponível em `http://127.0.0.1:8000/`. O endereço raiz redireciona para o Django Admin em `/admin/`.

## Django Admin

Acesse `http://127.0.0.1:8000/admin/` e autentique-se com o usuário criado pelo comando `createsuperuser`.

O painel permite administrar:

- Clientes, contatos, perfis, origens e interações
- Marcas
- Modelos
- Veículos
- Funcionários e grupos de permissões
- Registros de auditoria (somente leitura)
- Acessos e Segurança: tentativas, falhas e registros de login/logout; tentativas podem ser desbloqueadas por usuário + IP

O login bloqueia a combinação usuário + IP após 5 falhas por 2 horas. Novas tentativas durante o bloqueio não renovam o prazo, e um login bem-sucedido limpa as falhas dessa combinação. Usuários distintos na mesma rede não compartilham a contagem.

Cada desbloqueio manual registra o administrador responsável, o usuário e IP afetados, a quantidade de tentativas removidas e a data/hora. O histórico de desbloqueios é somente leitura e permanece separado da auditoria de alterações de negócio. Após atualizar a aplicação ou suas dependências, execute `./.venv/bin/python manage.py migrate` para aplicar as migrações do Axes e do registro de desbloqueios.

Em produção atrás de proxy reverso, configure a resolução de IP do Axes somente com cabeçalhos assegurados pelo proxy confiável; não confie diretamente em `X-Forwarded-For` fornecido pelo cliente.

## API e relatórios

A API REST está disponível sob `/api/v1/`. Os recursos incluem clientes, marcas, modelos, veículos e autenticação por sessão. A documentação de endpoints, permissões, filtros, paginação, relatórios e formato de erros está em [API.md](./API.md).

Os relatórios PDF são servidos nas rotas raiz `/relatorios/estoque/atual/` e `/relatorios/estoque/geral/`, fora do prefixo `/api/v1/`. Ambos exigem sessão autenticada e a permissão `estoque.view_inventory_analytics`, concedida aos grupos `ADMINISTRADOR` e `FUNCIONÁRIO`.

O app Financeiro centraliza contas a pagar/receber, baixas, saldo de contas e transferências. Seu fluxo de caixa usa as movimentações efetivas alocadas às parcelas; o fluxo futuro usa vencimentos. Consulte [API.md](./API.md) para endpoints, filtros e permissões. O grupo `FUNCIONÁRIO` recebe acesso operacional e analítico ao Financeiro por padrão.

Anexos financeiros são salvos em `backend/media/` por padrão. Em produção, configure `KAMBIO_MEDIA_ROOT` e o servidor de arquivos para disponibilizar os documentos.

O valor de aquisição legado de `EntradaEstoque` permanece histórico e não é convertido automaticamente em conta ou baixa financeira; migre esses dados somente com informações confirmadas de vencimento e liquidação.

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
./.venv/bin/python manage.py check

# Criar novas migrações após alterar os modelos
./.venv/bin/python manage.py makemigrations

# Aplicar migrações pendentes
./.venv/bin/python manage.py migrate

# Abrir o shell interativo do Django
./.venv/bin/python manage.py shell

# Executar os testes
./.venv/bin/python manage.py test

# Preparar um banco existente que ainda usa o usuário padrão do Django
./.venv/bin/python manage.py prepare_existing_auth_users
```
