# API do Kambio

Documentação dos recursos HTTP do projeto. Este arquivo deve ser atualizado sempre que um endpoint, campo ou regra de resposta for criado ou alterado.

> Estado atual: não existem endpoints REST personalizados implementados. Django REST Framework está instalado, mas apenas o Django Admin está disponível em `/admin/`.

## Ambiente local

- Base do projeto: `http://127.0.0.1:8000`
- Prefixo planejado para a API REST: `/api`
- Formato planejado: JSON
- Idioma dos campos: os mesmos nomes usados pelo domínio da aplicação

## Endpoints existentes

| Método | Caminho | Estado | Descrição |
|---|---|---|---|
| `GET` | `/admin/` | Implementado | Interface administrativa do Django |
| `GET` | `/admin/estoque/marca/` | Implementado | Listagem administrativa de marcas |
| `GET` | `/admin/estoque/modelo/` | Implementado | Listagem administrativa de modelos |
| `GET` | `/admin/estoque/veiculo/` | Implementado | Listagem administrativa de veículos |

> Os caminhos acima pertencem ao Django Admin e não constituem uma API JSON.

## Endpoints planejados

Os recursos abaixo representam a intenção inicial da API REST. Os caminhos podem mudar durante a implementação.

| Método | Caminho planejado | Descrição |
|---|---|---|
| `GET` | `/api/marcas/` | Listar marcas |
| `POST` | `/api/marcas/` | Criar marca |
| `GET` | `/api/marcas/{id}/` | Consultar uma marca |
| `PUT`/`PATCH` | `/api/marcas/{id}/` | Atualizar uma marca |
| `DELETE` | `/api/marcas/{id}/` | Excluir uma marca |
| `GET` | `/api/modelos/` | Listar modelos |
| `POST` | `/api/modelos/` | Criar modelo |
| `GET` | `/api/modelos/{id}/` | Consultar um modelo |
| `PUT`/`PATCH` | `/api/modelos/{id}/` | Atualizar um modelo |
| `DELETE` | `/api/modelos/{id}/` | Excluir um modelo |
| `GET` | `/api/veiculos/` | Listar veículos |
| `POST` | `/api/veiculos/` | Criar veículo |
| `GET` | `/api/veiculos/{id}/` | Consultar um veículo |
| `PUT`/`PATCH` | `/api/veiculos/{id}/` | Atualizar um veículo |
| `DELETE` | `/api/veiculos/{id}/` | Excluir um veículo |

## Recursos

### Marca

| Campo | Tipo | Obrigatório | Regras |
|---|---|---|---|
| `id` | inteiro | Somente leitura | Identificador gerado pelo banco |
| `nome` | texto | Sim | Máximo de 50 caracteres; único sem diferenciar maiúsculas e minúsculas |

### Modelo

| Campo | Tipo | Obrigatório | Regras |
|---|---|---|---|
| `id` | inteiro | Somente leitura | Identificador gerado pelo banco |
| `marca` | inteiro | Sim | ID de uma marca existente |
| `nome` | texto | Sim | Máximo de 80 caracteres; único dentro da mesma marca |

### Veículo

| Campo | Tipo | Obrigatório | Regras |
|---|---|---|---|
| `id` | inteiro | Somente leitura | Identificador gerado pelo banco |
| `placa` | texto | Sim | Máximo de 7 caracteres; formato `ABC1234` ou `ABC1D23`; única |
| `modelo` | inteiro | Sim | ID de um modelo existente |
| `versao` | texto | Não | Máximo de 100 caracteres |
| `chassi` | texto | Sim | 17 caracteres; único; não permite I, O ou Q |
| `renavam` | texto | Sim | 11 dígitos; único |
| `ano_fabricacao` | inteiro | Sim | Mínimo de 1900 |
| `ano_modelo` | inteiro | Sim | Mínimo de 1900 |
| `cor` | enum | Sim | Valores descritos em “Valores permitidos” |
| `combustivel` | enum | Sim | Valores descritos em “Valores permitidos” |
| `cambio` | enum | Sim | `manual` ou `automatico` |
| `quilometragem` | inteiro | Sim | Valor não negativo |
| `observacoes` | texto | Não | Texto livre |
| `data_entrada` | data | Sim | Formato ISO `YYYY-MM-DD` |
| `valor_entrada` | decimal | Sim | Valor maior que zero |
| `preco_anunciado` | decimal | Não | Valor maior que zero |
| `data_venda` | data | Condicional | Obrigatória quando `situacao` for `vendido` |
| `valor_venda` | decimal | Condicional | Obrigatório quando `situacao` for `vendido` |
| `situacao` | enum | Não | Padrão `em_preparacao` |
| `criado_em` | datetime | Somente leitura | Gerado na criação |
| `atualizado_em` | datetime | Somente leitura | Atualizado a cada alteração |

## Valores permitidos

### Situação

| Valor | Descrição |
|---|---|
| `em_preparacao` | Em preparação |
| `disponivel` | Disponível |
| `reservado` | Reservado |
| `vendido` | Vendido |
| `retirado` | Retirado |

### Cor

`amarela`, `azul`, `bege`, `branca`, `cinza`, `dourada`, `grena`, `laranja`, `marrom`, `prata`, `preta`, `rosa`, `roxa`, `verde`, `vermelha`, `fantasia`.

### Combustível

`gasolina`, `diesel`, `eletrico`, `hibrido`, `flex`, `etanol`.

### Câmbio

`manual`, `automatico`.

## Regras gerais planejadas

- Os endpoints REST devem aceitar e retornar JSON.
- Filtros, ordenação e paginação devem ser documentados no momento da implementação.
- Um `GET` para um recurso inexistente deve retornar `404 Not Found`.
- Dados inválidos devem retornar `400 Bad Request` com os campos validados.
- Marcas e modelos associados a veículos devem respeitar a proteção de integridade do banco.
- Operações de escrita devem exigir autenticação quando a autenticação da API estiver definida.

## Convenções a definir durante o desenvolvimento

- Estratégia de autenticação e autorização.
- Formato padronizado de erros.
- Estrutura e tamanho da paginação.
- Filtros e campos de ordenação.
- Política de versionamento da API.
