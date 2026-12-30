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

O navegador recebe o cookie de sessão `sessionid`. O login rotaciona o token CSRF; use o novo `csrfToken` da resposta ou o valor atualizado do cookie `csrftoken` nas próximas requisições. Credenciais inválidas retornam `400 Bad Request` com a mensagem genérica `Credenciais inválidas.`, tanto para um usuário existente quanto para um identificador inexistente.

Após 5 falhas para a mesma combinação de usuário e IP, o acesso dessa combinação fica bloqueado por 2 horas. Novas tentativas durante o bloqueio não prolongam o prazo; um login bem-sucedido limpa as falhas daquela combinação. O bloqueio retorna `429 Too Many Requests` com uma mensagem genérica:

```text
Acesso temporariamente bloqueado. Tente novamente mais tarde.
```

Usuários diferentes na mesma rede e o mesmo usuário em outro IP têm contagens independentes. Requisição sem CSRF válido retorna `403 Forbidden`.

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
| `ADMINISTRADOR` | Todas as permissões disponíveis no sistema |
| `FUNCIONÁRIO` | Consultar, cadastrar e editar clientes e seus registros relacionados; consultar os catálogos de clientes; consultar, cadastrar e editar marcas, modelos e veículos; sem exclusão, alteração de preço ou alteração de situação por padrão |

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

## Recursos do Financeiro

O Financeiro é a fonte única dos títulos, parcelas e movimentações da revenda. As rotas abaixo exigem sessão autenticada. O grupo `FUNCIONÁRIO` pode consultar e cadastrar os recursos operacionais; `ADMINISTRADOR` tem todas as permissões. Nenhum título, parcela, movimentação ou transferência pode ser excluído fisicamente.

| Recurso | Coleção/ação | Detalhe |
|---|---|---|
| Categorias | `/api/v1/financeiro/categorias/` | `/api/v1/financeiro/categorias/{id}/` |
| Títulos a pagar/receber | `/api/v1/financeiro/titulos/` | `/api/v1/financeiro/titulos/{id}/` |
| Cancelar título/parcela | `/api/v1/financeiro/titulos/{id}/cancelar/` | POST; pode receber `parcela_id` |
| Contas financeiras | `/api/v1/financeiro/contas/` | `/api/v1/financeiro/contas/{id}/` |
| Desativar conta | `/api/v1/financeiro/contas/{id}/desativar/` | POST |
| Registrar pagamento/recebimento | `/api/v1/financeiro/registrar-movimentacao/` | POST |
| Movimentações efetivadas | `/api/v1/financeiro/movimentacoes/` | `/api/v1/financeiro/movimentacoes/{id}/` |
| Transferências internas | `/api/v1/financeiro/transferencias/` | `/api/v1/financeiro/transferencias/{id}/` |
| Fechamentos | `/api/v1/financeiro/fechamentos/` | `/api/v1/financeiro/fechamentos/{id}/` |
| Reabrir período | `/api/v1/financeiro/fechamentos/{id}/reabrir/` | POST |
| Anexos | `/api/v1/financeiro/anexos/` | `/api/v1/financeiro/anexos/{id}/` |
| Saldos por conta | `/api/v1/financeiro/saldos/` | — |
| Fluxo realizado | `/api/v1/financeiro/fluxo-caixa/` | — |
| Fluxo futuro | `/api/v1/financeiro/fluxo-futuro/` | — |
| Contas abertas/vencidas | `/api/v1/financeiro/contas-abertas/` | — |
| Resultado por veículo | `/api/v1/financeiro/veiculos/{id}/` | — |

Categorias têm natureza `despesa` ou `receita`, podem ter uma subcategoria e são obrigatórias nos títulos. Categorias iniciais cobrem aquisição, peças, serviços, documentação, transporte, despesas fixas/administrativas, comissões, vendas de veículos e outras receitas. Categorias usadas não podem trocar de natureza. Títulos `a_pagar` usam categoria de despesa; títulos `a_receber`, categoria de receita.

O título exige `descricao`, `natureza`, `categoria`, `valor`, `data_competencia` e uma lista `parcelas_para_criar`. Cada parcela recebe `valor`, `data_vencimento` e, opcionalmente, `numero` e `observacoes`. A soma das parcelas deve ser exatamente igual ao valor líquido (`valor`). `valor_bruto` é opcional e representa o valor negociado antes de descontos; quando omitido, é igual a `valor` e não há desconto. `cliente` é o ID do cadastro em Clientes; o perfil inicial `Fornecedor/prestador` permite classificar empresas e prestadores sem duplicar o cadastro. `veiculo` é opcional. A origem futura pode usar `origem_tipo`, `origem_id` e `chave_idempotencia`; repetir a mesma chave e os mesmos dados retorna o título existente, e reutilizá-la com dados diferentes é rejeitado.

Exemplo de título a receber parcelado:

```http
POST /api/v1/financeiro/titulos/
Content-Type: application/json
X-CSRFToken: token-csrf

{
  "descricao": "Venda de veículo",
  "natureza": "a_receber",
  "categoria": 10,
  "valor": "30000.00",
  "valor_bruto": "30000.00",
  "data_competencia": "2026-01-05",
  "data_emissao": "2026-01-05",
  "parcelas_para_criar": [
    {"numero": 1, "valor": "10000.00", "data_vencimento": "2026-01-05"},
    {"numero": 2, "valor": "10000.00", "data_vencimento": "2026-02-05"},
    {"numero": 3, "valor": "10000.00", "data_vencimento": "2026-03-05"}
  ]
}
```

Títulos são somente leitura após a criação. Para corrigir um título sem baixas, cancele-o e registre outro; o cancelamento é bloqueado se houver parcela paga/recebida. A situação da parcela é calculada pelas baixas e vencimento (`aberta`, `parcial`, `liquidada`, `vencida` ou `cancelada`); não é editável diretamente.

Uma baixa exige `tipo` (`entrada`/`saida`), `valor`, `data`, `conta`, `forma_pagamento` e `alocacoes` (cada uma com `parcela_id` e `valor`). A soma das alocações deve ser igual ao movimento, cada alocação precisa corresponder à natureza e não pode superar o saldo da parcela. Pagamentos/recebimentos parciais usam novas movimentações para o saldo remanescente. Métodos disponíveis: `pix`, `dinheiro`, `transferencia`, `cartao`, `boleto`, `cheque` e `outra`.

Uma conta financeira tem `nome`, `tipo` (`caixa`, `bancaria` ou `outra`), `saldo_inicial`, `data_saldo_inicial` e `ativa`. O saldo atual é derivado do saldo inicial e do livro de movimentações. O saldo inicial não pode ser alterado após a primeira movimentação; contas com histórico devem ser desativadas, não excluídas.

Uma transferência exige `conta_origem`, `conta_destino`, `valor`, `data` e `forma_pagamento`. O Financeiro registra uma saída e uma entrada internas, vinculadas à transferência. Elas alteram os saldos das contas, mas não aparecem como receita ou despesa nos relatórios operacionais.

`GET /api/v1/financeiro/fluxo-caixa/` exige `data_inicio` e `data_fim` inclusivas (`YYYY-MM-DD`); aceita `categoria` e `tipo=entrada|saida`. A resposta contém linhas por alocação e `total_entradas`, `total_saidas` e `saldo_liquido`. Transferências internas são excluídas. O fluxo futuro aceita `data_inicio`, `data_fim` e `natureza=a_pagar|a_receber`; sem data inicial, consulta vencimentos a partir de hoje. Contas abertas aceitam `vencidas=true|false`. O resultado do veículo separa valor negociado, descontos, valor líquido contratado, custos diretos, resultado bruto, valores recebidos/pagos e pendências.

O campo legado `estoque.EntradaEstoque.valor_aquisicao` permanece histórico e somente leitura; não é importado automaticamente como título ou pagamento, pois não contém dados de vencimento, liquidação ou conta utilizada. Para obter resultado financeiro completo de veículos antigos, registre no Financeiro os valores históricos confirmados com suas condições corretas.

`POST /api/v1/financeiro/fechamentos/` recebe `ano`, `mes` e, opcionalmente, `observacoes`. Um período fechado bloqueia títulos com competência/vencimento naquele mês e movimentações efetivas nele. A reabertura exige a permissão de alteração do fechamento e é auditada. Anexos aceitam upload multipart com `arquivo`, `nome` e pelo menos um de `titulo` ou `movimentacao`. Em desenvolvimento, os arquivos ficam sob `backend/media/`; em produção, o servidor de arquivos deve servir o caminho configurado em `KAMBIO_MEDIA_ROOT`.

Permissões relevantes: `financeiro.view_analise_financeira` para saldos, consultas consolidadas e relatórios; `financeiro.change_titulofinanceiro` para cancelar título/parcela; `financeiro.change_contafinanceira` para desativar uma conta; `financeiro.change_fechamentofinanceiro` para reabrir um período. O grupo `FUNCIONÁRIO` recebe as permissões operacionais e analíticas, mas não exclusão física.

## Relatório PDF de fluxo de caixa

`GET /relatorios/financeiro/fluxo-caixa/` retorna PDF inline e exige sessão autenticada com `financeiro.view_analise_financeira`. Aceita `mes` (1–12), `ano` (a partir de 2000), `categoria` (ID) e `tipo=entrada|saida`; sem mês/ano, usa o período corrente. O relatório soma somente alocações de pagamentos/recebimentos efetivados no mês; transferências internas não entram nos totais.

## Recursos de clientes

Os endpoints de clientes exigem sessão autenticada. `GET`, `HEAD` e `OPTIONS` exigem a permissão `view` do modelo; `POST` exige `add`, `PUT` e `PATCH` exigem `change`, e `DELETE` exige `delete`. O grupo inicial `FUNCIONÁRIO` pode consultar, cadastrar e editar clientes, contatos, endereços, vínculos de perfil e interações; pode excluir contatos, endereços e vínculos de perfil. Para catálogos, esse grupo tem acesso somente de leitura. O grupo `ADMINISTRADOR` recebe todas as permissões por padrão.

Clientes e catálogos não podem ser excluídos fisicamente, mesmo que o usuário tenha permissão `delete` do modelo. Para clientes e catálogos, use `ativo=false` para inativar e `ativo=true` para reativar. Registros históricos continuam exibindo as referências que já usavam um catálogo inativado; novas associações precisam usar opções ativas.

#### Administração pelo Django Admin

Em `/admin/clientes/cliente/`, usuários com as permissões administrativas correspondentes podem cadastrar e consultar clientes. O formulário de detalhe reúne identificação e dados pessoais, endereço, contatos, perfis e interações; a listagem oferece busca e filtros por situação, tipo de pessoa, perfil, origem, período de cadastro, responsável pelo último contato e data do último contato. A ação **Acompanhamento** exibe clientes ativos com o último contato, o próximo contato e o responsável, com filtros por texto, responsável e período do último contato. Os catálogos são administrados nas seções **Perfis de relacionamento**, **Origens do contato** e **Tipos de interação**; podem ser inativados ou reativados, mas não excluídos.

| Recurso | Coleção | Detalhe |
|---|---|---|
| Clientes | `/api/v1/clientes/` | `/api/v1/clientes/{id}/` |
| Acompanhamento | `/api/v1/clientes/acompanhamento/` | — |
| Endereços | `/api/v1/enderecos-clientes/` | `/api/v1/enderecos-clientes/{id}/` |
| Contatos | `/api/v1/contatos-clientes/` | `/api/v1/contatos-clientes/{id}/` |
| Interações | `/api/v1/interacoes-clientes/` | `/api/v1/interacoes-clientes/{id}/` |
| Perfis de relacionamento | `/api/v1/perfis-relacionamento/` | `/api/v1/perfis-relacionamento/{id}/` |
| Origens de contato | `/api/v1/origens-contato/` | `/api/v1/origens-contato/{id}/` |
| Tipos de interação | `/api/v1/tipos-interacao/` | `/api/v1/tipos-interacao/{id}/` |

As coleções aceitam `GET` e `POST`; os detalhes aceitam `GET`, `PUT` e `PATCH`. `DELETE` é bloqueado para clientes e catálogos. Para contatos, endereços, interações e vínculos de perfil, exclusão depende da permissão `delete` apropriada. Os perfis de um cliente são gerenciados pelo campo `perfis` no endpoint de clientes, não há endpoint separado para os vínculos.

### Cliente

Exemplo de criação:

```http
POST /api/v1/clientes/
Content-Type: application/json
X-CSRFToken: token-csrf

{
  "tipo_pessoa": "fisica",
  "nome": "Ana Souza",
  "documento": "529.982.247-25",
  "origem_contato": 1,
  "perfis": [1]
}
```

`tipo_pessoa` e `nome` são os únicos campos obrigatórios. CPF/CNPJ é normalizado para letras maiúsculas e dígitos, validado conforme o tipo de pessoa e não pode se repetir. O documento é opcional. Pessoa física aceita `data_nascimento`, pessoa jurídica aceita `nome_fantasia`. `origem_contato` e `perfis` recebem IDs; os IDs informados precisam estar ativos, exceto referências inativas que já estejam associadas ao cliente e sejam mantidas sem alteração.

| Campo | Tipo | Obrigatório | Regras |
|---|---|---|---|
| `id` | inteiro | Somente leitura | Gerado pelo banco |
| `tipo_pessoa` | enum | Sim | `fisica` ou `juridica` |
| `nome` | texto | Sim | Nome completo ou razão social |
| `nome_fantasia` | texto | Não | Usado para pessoa jurídica |
| `documento` | texto ou vazio | Não | CPF/CNPJ válido para o tipo de pessoa; normalizado e único |
| `data_nascimento` | data ou nulo | Não | `YYYY-MM-DD`; somente pessoa física |
| `observacoes` | texto | Não | Texto livre |
| `origem_contato` | inteiro ou nulo | Não | ID de origem ativa |
| `perfis` | lista de inteiros | Não | IDs de perfis ativos; vários perfis são permitidos |
| `ativo` | booleano | Não | Padrão `true`; inativar em vez de excluir |
| `criado_em`, `atualizado_em` | datetime | Somente leitura | ISO 8601 |

`GET /api/v1/clientes/{id}/` retorna também `endereco` (objeto ou `null`), `contatos` e `interacoes`. Nas listagens, cada cliente inclui `ultimo_contato`, `proximo_contato`, `responsavel_ultimo_contato_id` e `responsavel_ultimo_contato`, derivados da interação mais recente por data/hora. `proximo_contato` é o próximo contato definido nessa interação e pode ser `null`.

### Contatos, endereço e interações

Um cliente pode ter vários contatos. `tipo` do contato aceita `telefone` ou `email`; para e-mail, `valor` deve ser um endereço válido. Se nenhum principal existir, o primeiro contato criado se torna principal. Ao marcar outro contato como principal, o anterior é desmarcado automaticamente; a API impede deixar um cliente com contatos sem nenhum principal. Um contato não pode ser transferido para outro cliente. Campos: `cliente` (ID), `tipo`, `valor`, `descricao` e `principal`.

Cada cliente pode ter um único endereço, criado ou editado em `/api/v1/enderecos-clientes/`. Campos: `cliente` (ID), `cep`, `rua`, `numero`, `complemento`, `bairro`, `cidade` e `estado`; os componentes do endereço são opcionais.

Uma interação exige `cliente` (ID), `tipo` (ID de tipo ativo) e `descricao`. `data_hora` é um datetime ISO 8601 e assume o horário atual quando omitido. `responsavel` é o UUID do funcionário ativo e é opcional; a resposta inclui `tipo_nome` e `responsavel_nome`. `proximo_contato` é um datetime opcional. Referências inativas existentes podem ser mantidas ao editar outros campos da interação, mas não usadas em novas interações ou substituições.

Os catálogos de perfil, origem e tipo de interação podem ser administrados por usuários com as permissões `add` e `change` dos respectivos modelos; as alterações de `ativo` fazem a inativação e reativação. Campos de perfil: `nome`, `descricao`, `ativo`; origem e tipo: `nome`, `ativo`.

### Acompanhamento, filtros e ordenação

`GET /api/v1/clientes/acompanhamento/` retorna clientes ativos, paginados, priorizando a data de próximo contato mais próxima; clientes sem próximo contato definido aparecem depois dos que têm uma data agendada. Campos resumidos incluem nome, tipo de pessoa, último e próximo contato e funcionário responsável pelo último contato. O endpoint também aceita os filtros de cliente descritos abaixo.

Em `/api/v1/clientes/` e no acompanhamento:

| Parâmetro | Descrição |
|---|---|
| `search` | Busca por nome, nome fantasia, CPF/CNPJ ou valor de contato. Documento formatado também é aceito. |
| `tipo_pessoa` | `fisica` ou `juridica` |
| `perfis` | ID de perfil; pode ser repetido para combinar perfis |
| `origem_contato` | ID da origem |
| `responsavel` | UUID do responsável da interação mais recente |
| `ativo` | `true` ou `false` |
| `cadastro_de`, `cadastro_ate` | Limites inclusivos de cadastro, `YYYY-MM-DD` |
| `ultimo_contato_de`, `ultimo_contato_ate` | Limites inclusivos da data da interação mais recente, `YYYY-MM-DD` |
| `ordering` | `nome`, `tipo_pessoa`, `criado_em`, `ultimo_contato_data_hora` ou `proximo_contato_data_hora`; prefixe com `-` para ordem decrescente |

Em `/api/v1/contatos-clientes/`, filtros disponíveis: `cliente`, `tipo`, `principal`; busca por `search` em valor ou nome do cliente. Em `/api/v1/enderecos-clientes/`: filtro `cliente` e busca em rua, bairro, cidade ou nome do cliente. Em `/api/v1/interacoes-clientes/`: filtros `cliente`, `tipo`, `responsavel`, `data_de`, `data_ate`, `proximo_contato_de` e `proximo_contato_ate` (datas inclusivas); busca por `search` em cliente, tipo, responsável ou descrição. Cada catálogo aceita filtro `ativo` e `search` no nome; perfis também permitem busca na descrição.

Exemplo de listagem de clientes acompanhados de um responsável, com busca por nome ou documento:

```http
GET /api/v1/clientes/acompanhamento/?responsavel=uuid-do-funcionario&search=Ana
```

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
| `429` | Limite de falhas de login atingido para usuário + IP |

## Auditoria

Criações, alterações e exclusões feitas pela API e pelo Django Admin são registradas com responsável, ação, entidade, identificador e data/hora. Alterações guardam os valores anteriores e posteriores. Senhas nunca são incluídas.

Os registros são gerados pelo backend e podem ser consultados em modo somente leitura por usuários autorizados na seção **Auditoria** do Django Admin. Ainda não há endpoint REST para consultar auditoria.

Os eventos de autenticação são separados da auditoria de negócio e aparecem na seção **Acessos e Segurança** do Django Admin. Tentativas, falhas e eventos de login/logout são fornecidos pelo Axes. Um administrador autorizado pode desbloquear combinações usuário + IP na lista de tentativas; a ação remove todas as tentativas daquela combinação, mas mantém um registro somente leitura com o administrador, o usuário, o IP, a quantidade removida e a data/hora. Não há endpoint REST para esses eventos.

## Recursos ainda não disponíveis

Não há endpoints para vendas, fotografias ou dashboard. A permissão de analytics dá acesso somente aos relatórios PDF descritos acima; não há endpoints de indicadores JSON.
