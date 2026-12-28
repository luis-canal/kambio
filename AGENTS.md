# Instruções para agentes de IA

Leia estas instruções antes de analisar ou alterar este repositório. Elas complementam os pedidos do usuário; se houver conflito, siga o pedido explícito do usuário sem ignorar requisitos de segurança.

## Contexto do projeto

- Kambio é um sistema Django para gestão de revendas de veículos.
- O backend fica em `backend/` e usa Django, Django REST Framework, `django-filter` e SQLite local.
- Os apps existentes incluem `accounts`, `auditoria`, `estoque` e `relatorios`.
- A documentação da API fica em `API.md`; o contexto geral do projeto fica em `README.md`.

## Antes de alterar código

- Examine o estado do Git e os arquivos relevantes antes de editar. Preserve mudanças locais que não fazem parte da tarefa.
- Procure padrões existentes no app relacionado e siga-os para modelos, serviços, Admin, API, permissões, auditoria, testes e mensagens de erro.
- Faça a menor alteração que resolva o pedido. Não refatore nem corrija problemas não relacionados.
- Não presuma que uma operação destrutiva é desejada. Preserve dados e histórico; prefira inativação quando esse for o padrão do domínio.
- Se um requisito permitir interpretações com efeitos funcionais diferentes, esclareça a decisão em vez de inventar comportamento.

## Idioma e nomes

- Escreva documentação, textos de interface, mensagens de validação e comentários em português do Brasil.
- Em código novo de domínio, prefira nomes em português para modelos, variáveis, funções, métodos, atributos e parâmetros, usando `snake_case` para identificadores Python e `PascalCase` para classes.
- Mantenha nomes exigidos por Django, DRF, bibliotecas e protocolos, além dos nomes já estabelecidos em código existente. Não renomeie APIs ou identificadores existentes sem necessidade do pedido.
- Prefira nomes claros e consistentes com o vocabulário de negócio já usado no repositório.

## Backend Django

- Execute comandos do backend a partir do diretório `backend/`.
- Use o ambiente virtual documentado pelo projeto (`backend/.venv`), sem depender da ativação do shell:

  ```bash
  cd backend
  ./.venv/bin/python manage.py check
  ./.venv/bin/python manage.py test
  ```

- Para testes direcionados, passe o app ou o caminho/nome de teste ao comando `manage.py test`.
- Após alterar modelos, gere migrações com `./.venv/bin/python manage.py makemigrations`, revise os arquivos gerados e valide com `./.venv/bin/python manage.py makemigrations --check` e os testes pertinentes.
- Não aplique migrações (`migrate`) nem altere o banco local como parte de validação rotineira, salvo quando a tarefa exigir explicitamente.
- Não instale dependências sem que um manifesto tenha sido alterado ou que uma ferramenta necessária esteja ausente.
- Se `backend/.venv` não existir, confira o ambiente disponível e as instruções do `README.md` antes de escolher outro interpretador; não crie nem substitua ambientes automaticamente.

## Django, API e dados

- Use as permissões e o modelo de usuário customizado já configurados; não presuma que o usuário padrão do Django seja o funcionário do sistema.
- Na API, siga os padrões atuais para autenticação, permissões, paginação, filtros, ordenação, validação e formato de erros.
- Registre alterações na documentação da API quando mudar rotas, permissões, parâmetros ou formatos de resposta; atualize também o `README.md` quando o contexto geral ou os comandos documentados mudarem.
- Mantenha validações importantes no backend e use restrições de banco quando adequadas para proteger invariantes.
- Preserve trilhas de auditoria e referências históricas. Não exponha dados pessoais ou segredos em logs, mensagens, exemplos ou testes.

## Testes e entrega

- Rode a menor verificação que cubra a alteração; amplie a execução se os resultados apontarem necessidade.
- Adicione testes focados para comportamentos novos ou corrigidos, incluindo casos de borda relevantes.
- Não declare testes, comandos ou validações como bem-sucedidos sem executá-los.
- Ao concluir, informe resumidamente o que mudou e quais verificações foram executadas, incluindo falhas ou limitações relevantes.
