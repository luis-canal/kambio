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
| `estoque.delete_veiculo` + `estoque.delete_vehicle_without_operations` | Excluir veículo sem entradas de estoque ou outras operações vinculadas |
| `estoque.change_stock_entry_status` | Alterar situação da entrada de estoque, incluindo marcar como vendido ou retirado |
| `estoque.change_stock_entry_price` | Alterar `preco_anunciado` da entrada de estoque |
| `estoque.delete_vehicle_photo` | Permissão reservada para o módulo de fotos |
| `estoque.view_inventory_analytics` | Acessar relatórios PDF de estoque |

Marcas e modelos não podem ser excluídos fisicamente; use `ativo=false` para desativá-los. Veículos com entradas de estoque não podem ser excluídos mesmo que o usuário tenha as permissões de exclusão. Grupos e permissões podem ser administrados no Django Admin. Os grupos `ADMINISTRADOR` e `FUNCIONÁRIO` recebem `estoque.view_inventory_analytics` por padrão.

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
| `data_saida_de`, `data_saida_ate` | `YYYY-MM-DD` | Apenas no relatório geral; filtra a data operacional de saída da entrada pelos limites inclusivos. |

O estoque atual aceita `em_preparacao`, `disponivel` e `reservado`. O geral aceita também `vendido` e `retirado`. O período de saída usa `EntradaEstoque.data_saida`. O relatório geral mantém os campos de total vendido, atualmente zerados até a integração com o módulo de vendas. Parâmetros inválidos retornam `400 Bad Request`; uma sessão sem permissão recebe `403 Forbidden`.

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

As rotas de marcas, modelos e veículos oferecem `GET` de coleção e detalhe, `POST` na coleção e `PUT`/`PATCH` no detalhe. Exclusão física de marca/modelo não é permitida. `DELETE` de veículo exige as permissões descritas acima e não é permitido se houver qualquer entrada de estoque vinculada.

| Recurso | Coleção | Detalhe |
|---|---|---|
| Marcas | `/api/v1/marcas/` | `/api/v1/marcas/{id}/` |
| Modelos | `/api/v1/modelos/` | `/api/v1/modelos/{id}/` |
| Veículos | `/api/v1/veiculos/` | `/api/v1/veiculos/{id}/` |
| Entradas de estoque | `/api/v1/entradas-estoque/` | `/api/v1/entradas-estoque/{id}/` |
| Histórico de quilometragem | — | `/api/v1/veiculos/{id}/quilometragem/` |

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
| `ativo` | booleano | Não | Padrão `true`; desativar em vez de excluir |

### Modelo

| Campo | Tipo | Obrigatório | Regras |
|---|---|---|---|
| `id` | inteiro | Somente leitura | Gerado pelo banco |
| `marca` | inteiro | Sim | ID de uma marca existente |
| `nome` | texto | Sim | Até 80 caracteres; único dentro da mesma marca |
| `ativo` | booleano | Não | Padrão `true`; modelos inativos não podem ser usados em novos cadastros |

### Veículo

| Campo | Tipo | Obrigatório | Regras |
|---|---|---|---|
| `id` | inteiro | Somente leitura | Gerado pelo banco |
| `codigo_interno` | UUID | Somente leitura | Gerado na criação |
| `tipo` | enum | Não | Padrão `automovel` |
| `placa` | texto ou nulo | Não | Formato `ABC1234` ou `ABC1D23`; única quando preenchida |
| `modelo` | inteiro | Sim | ID de modelo ativo de marca ativa |
| `versao` | texto | Não | Até 100 caracteres |
| `chassi` | texto ou nulo | Não | Até 30 caracteres; único; VIN de 17 caracteres não pode conter I, O ou Q |
| `renavam` | texto ou nulo | Não | 11 dígitos; único |
| `ano_fabricacao` | inteiro ou nulo | Não | Mínimo de 1900 |
| `ano_modelo` | inteiro ou nulo | Não | Mínimo de 1900 e não anterior ao ano de fabricação |
| `cor` | enum | Não | Ver valores permitidos |
| `combustivel` | enum | Não | Ver valores permitidos |
| `cambio` | enum | Não | `manual` ou `automatico` |
| `quilometragem` | inteiro ou nulo | Não | Valor não negativo; leitura inicial no cadastro. Atualizações são feitas pela ação específica e não podem diminuir |
| `observacoes` | texto | Não | Texto livre |
| `criado_em` | datetime | Somente leitura | Gerado na criação |
| `atualizado_em` | datetime | Somente leitura | Atualizado a cada alteração |

`data_entrada`, `preco_anunciado` e `situacao` pertencem à entrada de estoque, não ao veículo. O estoque registra apenas a situação comercial; data e valor de venda serão responsabilidade do futuro módulo de vendas. O custo de aquisição histórico continua disponível como somente leitura até a migração para Financeiro; novas entradas não aceitam custo pelo Estoque.

### Entrada de estoque

| Campo | Tipo | Obrigatório | Regras |
|---|---|---|---|
| `veiculo` | inteiro | Sim | Veículo com marca e modelo ativos; imutável após a criação |
| `data_entrada` | data | Sim | Formato `YYYY-MM-DD`; imutável após a criação |
| `valor_aquisicao` | decimal ou nulo | Somente leitura | Dado legado até sua migração para Financeiro; não pode ser enviado na API |
| `origem` | enum | Não | `compra`, `consignacao`, `troca`, `devolucao` ou `outra`; imutável após a criação |
| `observacoes` | texto | Não | Texto livre |
| `situacao` | enum | Somente leitura | Alterar pela ação `/situacao/`, com `estoque.change_stock_entry_status` e transições válidas |
| `preco_anunciado` | decimal ou nulo | Não | Maior que zero; alteração exige `estoque.change_stock_entry_price` |
| `encerrada`, `data_saida` | booleano/data ou nulo | Somente leitura | Definidos pelo ciclo de situação |

Para registrar uma quilometragem após o cadastro, envie `POST /api/v1/veiculos/{id}/quilometragem/` com `{"quilometragem": 12345, "motivo": "Revisão"}`. A mesma rota aceita `GET` e retorna as medições com data/hora e responsável. O valor corrente também é atualizado em `Veiculo.quilometragem`. A permissão de escrita é `estoque.change_veiculo`.

### Valores permitidos

- Situação da entrada: `em_preparacao`, `disponivel`, `reservado`, `vendido`, `retirado`.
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
