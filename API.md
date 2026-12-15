# API do Kambio

Documentação da API REST implementada. Atualize este documento junto com qualquer mudança de rota, permissão, parâmetro ou formato de resposta.

## Base e convenções

- Base local: `http://127.0.0.1:8000`
- Prefixo e versão: `/api/v1/`
- Formato: JSON (`application/json`)
- Datas: `YYYY-MM-DD`; timestamps em ISO 8601
- Listagens: paginação por número de página, 20 itens por padrão
- Autenticação: sessão Django em cookie; operações de escrita exigem CSRF

## Sessão e autenticação

Todos os recursos de estoque exigem autenticação. O fluxo usa o usuário nativo customizado do Django, baseado em `AbstractUser`, com identificador UUID, `username`, `full_name`, senha com hash, `is_active`, `date_joined` e `last_login`.

| Método | Caminho | Acesso | Descrição |
|---|---|---|---|
| `GET` | `/api/v1/auth/csrf/` | Público | Emite cookie CSRF e retorna o token |
| `POST` | `/api/v1/auth/session/` | Público + CSRF | Valida credenciais e inicia sessão |
| `POST` | `/api/v1/auth/logout/` | Sessão autenticada + CSRF | Encerra a sessão |

### Obter token CSRF

```http
GET /api/v1/auth/csrf/
```

Resposta `200 OK`:

```json
{
  "csrfToken": "token-csrf"
}
```

O endpoint também define o cookie `csrftoken`. Envie o valor retornado no cabeçalho `X-CSRFToken` em requisições `POST`, `PUT`, `PATCH` e `DELETE`, incluindo login e logout.

### Iniciar sessão

```http
POST /api/v1/auth/session/
Content-Type: application/json
X-CSRFToken: token-csrf

{
  "username": "joao.silva",
  "password": "senha"
}
```

Resposta `200 OK`:

```json
{
  "id": "uuid-do-funcionario",
  "username": "joao.silva",
  "full_name": "João da Silva",
  "groups": ["FUNCIONÁRIO"],
  "csrfToken": "novo-token-csrf"
}
```

O navegador recebe o cookie de sessão `sessionid`. O login rotaciona o token CSRF; use o novo `csrfToken` da resposta ou o valor atualizado do cookie `csrftoken` nas próximas requisições. Credenciais inválidas retornam `400 Bad Request` sem revelar se o usuário existe. Requisição sem CSRF válido retorna `403 Forbidden`.

### Encerrar sessão

```http
POST /api/v1/auth/logout/
X-CSRFToken: token-csrf
```

Resposta `200 OK`:

```json
{
  "detail": "Sessão encerrada."
}
```

## Autorização

O Django Groups e Permissions controlam o acesso. As operações de escrita na API exigem sessão autenticada e a permissão do modelo correspondente.

| Grupo inicial | Acesso padrão |
|---|---|
| `ADMINISTRADOR` | Todas as permissões dos módulos de usuários, estoque e auditoria |
| `FUNCIONÁRIO` | Consultar, cadastrar e editar marcas, modelos e veículos; sem exclusão, alteração de preço ou alteração de situação por padrão |

Permissões granulares de veículo:

| Permissão | Efeito |
|---|---|
| `estoque.view_veiculo` | Consultar veículos |
| `estoque.add_veiculo` | Cadastrar veículos |
| `estoque.change_veiculo` | Editar campos operacionais |
| `estoque.delete_veiculo` | Excluir veículos |
| `estoque.change_vehicle_status` | Enviar `situacao` ao criar ou alterar veículo |
| `estoque.change_vehicle_price` | Enviar `preco_anunciado` ao criar ou alterar veículo |
| `estoque.delete_vehicle_photo` | Permissão reservada para o módulo de fotos |
| `estoque.view_inventory_analytics` | Acessar relatórios PDF de estoque |

As permissões padrão `add_*`, `view_*`, `change_*` e `delete_*` também são aplicadas a marcas e modelos. Grupos e permissões podem ser administrados no Django Admin. Os grupos `ADMINISTRADOR` e `FUNCIONÁRIO` recebem `estoque.view_inventory_analytics` por padrão.

## Relatórios PDF de estoque

Os relatórios são endpoints GET na raiz do servidor, fora do prefixo `/api/v1/`. Ambos exigem sessão autenticada e a permissão `estoque.view_inventory_analytics`; os grupos padrão `ADMINISTRADOR` e `FUNCIONÁRIO` têm acesso. A resposta é `application/pdf` com `Content-Disposition: inline` para exibição no navegador.

| Método | Caminho | Acesso | Descrição |
|---|---|---|---|
| `GET` | `/relatorios/estoque/atual/` | Sessão + `estoque.view_inventory_analytics` | PDF do estoque em preparação, disponível e reservado |
| `GET` | `/relatorios/estoque/geral/` | Sessão + `estoque.view_inventory_analytics` | PDF de veículos em todos os status |

Os parâmetros abaixo podem ser combinados nos dois relatórios:

| Parâmetro | Formato | Descrição |
|---|---|---|
| `situacao` | valor repetido | Filtra status; envie um parâmetro por status. Sem parâmetro, aplica o conjunto padrão do relatório. |
| `busca` | texto | Busca parcial, sem diferenciar maiúsculas, no nome da marca ou do modelo. |
| `ano_min`, `ano_max` | inteiro | Limites inclusivos de `ano_modelo`. |
| `data_entrada_de`, `data_entrada_ate` | `YYYY-MM-DD` | Limites inclusivos de data de entrada. |
| `preco_min`, `preco_max` | decimal | Limites inclusivos de preço anunciado. |
| `data_saida_de`, `data_saida_ate` | `YYYY-MM-DD` | Apenas no relatório geral; filtra `data_venda` pelos limites inclusivos. |

O estoque atual aceita `em_preparacao`, `disponivel` e `reservado`. O geral aceita também `vendido` e `retirado`. O período de saída usa `data_venda`; por isso, veículos retirados sem data de venda não correspondem a esse filtro. Parâmetros inválidos retornam `400 Bad Request`; uma sessão sem permissão recebe `403 Forbidden`.

Exemplo de relatório atual com dois status e outros filtros:

```http
GET /relatorios/estoque/atual/?situacao=disponivel&situacao=reservado&busca=honda&ano_min=2023&ano_max=2025&preco_min=50000&preco_max=150000
```

Exemplo de relatório geral por período de saída:

```http
GET /relatorios/estoque/geral/?data_saida_de=2025-01-01&data_saida_ate=2025-12-31
```

Para geração do PDF, o backend depende do pacote Python `WeasyPrint` e das bibliotecas de sistema Pango e HarfBuzz (`libpango-1.0-0`, `libpangoft2-1.0-0` e `libharfbuzz0b` em Debian/Ubuntu). Consulte o `README.md` para instalação local.

## Recursos de estoque

As três rotas oferecem `GET` de coleção e detalhe, `POST` na coleção, `PUT`/`PATCH` no detalhe e `DELETE` no detalhe.

| Recurso | Coleção | Detalhe |
|---|---|---|
| Marcas | `/api/v1/marcas/` | `/api/v1/marcas/{id}/` |
| Modelos | `/api/v1/modelos/` | `/api/v1/modelos/{id}/` |
| Veículos | `/api/v1/veiculos/` | `/api/v1/veiculos/{id}/` |

Exemplo de criação de marca:

```http
POST /api/v1/marcas/
Content-Type: application/json
X-CSRFToken: token-csrf

{
  "nome": "Honda"
}
```

Resposta `201 Created`:

```json
{
  "id": 1,
  "nome": "Honda"
}
```

### Marca

| Campo | Tipo | Obrigatório | Regras |
|---|---|---|---|
| `id` | inteiro | Somente leitura | Gerado pelo banco |
| `nome` | texto | Sim | Até 50 caracteres; único sem diferenciar maiúsculas/minúsculas |

### Modelo

| Campo | Tipo | Obrigatório | Regras |
|---|---|---|---|
| `id` | inteiro | Somente leitura | Gerado pelo banco |
| `marca` | inteiro | Sim | ID de uma marca existente |
| `nome` | texto | Sim | Até 80 caracteres; único dentro da mesma marca |

### Veículo

| Campo | Tipo | Obrigatório | Regras |
|---|---|---|---|
| `id` | inteiro | Somente leitura | Gerado pelo banco |
| `placa` | texto | Sim | Formato `ABC1234` ou `ABC1D23`; única |
| `modelo` | inteiro | Sim | ID de um modelo existente |
| `versao` | texto | Não | Até 100 caracteres |
| `chassi` | texto | Sim | 17 caracteres; único; sem I, O ou Q |
| `renavam` | texto | Sim | 11 dígitos; único |
| `ano_fabricacao` | inteiro | Sim | Mínimo de 1900 |
| `ano_modelo` | inteiro | Sim | Mínimo de 1900 |
| `cor` | enum | Sim | Ver valores permitidos |
| `combustivel` | enum | Sim | Ver valores permitidos |
| `cambio` | enum | Sim | `manual` ou `automatico` |
| `quilometragem` | inteiro | Sim | Valor não negativo |
| `observacoes` | texto | Não | Texto livre |
| `data_entrada` | data | Sim | Formato `YYYY-MM-DD` |
| `valor_entrada` | decimal | Sim | Maior que zero |
| `preco_anunciado` | decimal | Não | Maior que zero; exige `change_vehicle_price` quando enviado |
| `data_venda` | data | Condicional | Obrigatória se `situacao` for `vendido` |
| `valor_venda` | decimal | Condicional | Obrigatório se `situacao` for `vendido` |
| `situacao` | enum | Não | Padrão `em_preparacao`; exige `change_vehicle_status` quando enviado |
| `criado_em` | datetime | Somente leitura | Gerado na criação |
| `atualizado_em` | datetime | Somente leitura | Atualizado a cada alteração |

### Valores permitidos

- Situação: `em_preparacao`, `disponivel`, `reservado`, `vendido`, `retirado`.
- Cor: `amarela`, `azul`, `bege`, `branca`, `cinza`, `dourada`, `grena`, `laranja`, `marrom`, `prata`, `preta`, `rosa`, `roxa`, `verde`, `vermelha`, `fantasia`.
- Combustível: `gasolina`, `diesel`, `eletrico`, `hibrido`, `flex`, `etanol`.
- Câmbio: `manual`, `automatico`.

## Paginação

As listagens usam `PageNumberPagination`. A página inicial é `1`; o tamanho fixo padrão é 20 registros. Use `page` para selecionar outra página:

```http
GET /api/v1/veiculos/
```

Resposta da primeira página:

```json
{
  "count": 42,
  "next": "http://127.0.0.1:8000/api/v1/veiculos/?page=2",
  "previous": null,
  "results": []
}
```

Não há parâmetro para alterar o tamanho da página.

## Filtros, busca e ordenação

Os parâmetros são query strings. `search` procura texto nos campos indicados e `ordering` aceita campos separados por vírgula; prefixe um campo com `-` para ordenar em ordem decrescente.

### Marcas

- Busca: `search` em `nome`.
- Ordenação: `nome`, `id`.

### Modelos

- Filtro: `marca` (ID da marca).
- Busca: `search` em `nome` do modelo e `nome` da marca.
- Ordenação: `nome`, `marca__nome`, `id`.

### Veículos

- Filtros exatos: `situacao`, `modelo` (ID), `marca` (ID), `ano_fabricacao`, `ano_modelo`, `cor`, `combustivel`, `cambio`.
- Faixa de preço: `preco_min`, `preco_max`.
- Busca: `search` em `placa`, `versao`, nome do modelo e nome da marca.
- Ordenação: `criado_em`, `ano_fabricacao`, `ano_modelo`, `quilometragem`, `preco_anunciado`.

Exemplo:

```http
GET /api/v1/veiculos/?marca=2&situacao=disponivel&search=Civic&ordering=-ano_modelo
```

## Erros

Erros tratados pela API seguem Problem Details (RFC 9457), com `Content-Type: application/problem+json`. Erros de validação incluem a extensão `errors`.

```json
{
  "type": "about:blank",
  "title": "Bad Request",
  "status": 400,
  "detail": "A requisição contém dados inválidos.",
  "instance": "/api/v1/marcas/",
  "errors": {
    "nome": ["This field is required."]
  }
}
```

Códigos comuns:

| Status | Uso |
|---|---|
| `400` | Dados inválidos ou credenciais inválidas |
| `403` | Sessão ausente, permissão insuficiente ou CSRF inválido |
| `404` | Recurso não encontrado |
| `405` | Método HTTP não permitido |

## Auditoria

Criações, alterações e exclusões feitas pela API e pelo Django Admin são registradas com responsável, ação, entidade, identificador e data/hora. Alterações guardam os valores anteriores e posteriores. Senhas nunca são incluídas.

Os registros são gerados pelo backend e podem ser consultados em modo somente leitura por usuários autorizados na seção **Auditoria** do Django Admin. Ainda não há endpoint REST para consultar auditoria.

## Recursos ainda não disponíveis

Não há endpoints para clientes, vendas, fotografias ou dashboard. A permissão de analytics dá acesso somente aos relatórios PDF descritos acima; não há endpoints de indicadores JSON.
