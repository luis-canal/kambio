from datetime import timedelta

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import RequestFactory, TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from auditoria.models import RegistroAuditoria

from .admin import (
    ClienteAdmin,
    ClienteAdminForm,
    InteracaoClienteInlineForm,
    VinculoPerfilClienteInlineForm,
)
from .models import (
    Cliente,
    ContatoCliente,
    InteracaoCliente,
    OrigemContato,
    PerfilRelacionamento,
    TipoInteracao,
    VinculoPerfilCliente,
)


class ClienteModelTests(TestCase):
    def test_migracao_cria_catalogos_iniciais(self):
        self.assertSetEqual(
            set(PerfilRelacionamento.objects.values_list("nome", flat=True)),
            {
                "Interessado",
                "Comprador",
                "Vendedor",
                "Consignante",
                "Fornecedor/prestador",
            },
        )
        self.assertSetEqual(
            set(OrigemContato.objects.values_list("nome", flat=True)),
            {
                "Indicação",
                "Instagram",
                "Facebook",
                "WhatsApp",
                "Marketplace",
                "Passou pela loja",
                "Cliente antigo",
                "Outros",
            },
        )
        self.assertSetEqual(
            set(TipoInteracao.objects.values_list("nome", flat=True)),
            {"Ligação", "WhatsApp", "Visita", "E-mail", "Outro"},
        )

    def test_cliente_requer_apenas_tipo_e_nome(self):
        cliente = Cliente(
            tipo_pessoa=Cliente.TipoPessoa.FISICA,
            nome="João Silva",
        )

        cliente.full_clean()
        cliente.save()

        self.assertTrue(cliente.ativo)
        self.assertFalse(cliente.contatos.exists())
        self.assertFalse(cliente.perfis.exists())
        self.assertIsNone(cliente.origem_contato)

    def test_documentos_sao_normalizados_e_validados_por_tipo(self):
        cliente_fisico = Cliente(
            tipo_pessoa=Cliente.TipoPessoa.FISICA,
            nome="João Silva",
            documento="529.982.247-25",
        )
        cliente_fisico.full_clean()
        self.assertEqual(cliente_fisico.documento, "52998224725")

        cliente_juridico = Cliente(
            tipo_pessoa=Cliente.TipoPessoa.JURIDICA,
            nome="Empresa Exemplo",
            documento="11.222.333/0001-81",
        )
        cliente_juridico.full_clean()
        self.assertEqual(cliente_juridico.documento, "11222333000181")

        documento_invalido = Cliente(
            tipo_pessoa=Cliente.TipoPessoa.FISICA,
            nome="Documento inválido",
            documento="529.982.247-24",
        )
        with self.assertRaises(ValidationError):
            documento_invalido.full_clean()

        tipo_incorreto = Cliente(
            tipo_pessoa=Cliente.TipoPessoa.FISICA,
            nome="Tipo incorreto",
            documento="11.222.333/0001-81",
        )
        with self.assertRaises(ValidationError):
            tipo_incorreto.full_clean()

    def test_documento_normalizado_nao_pode_ser_repetido(self):
        Cliente.objects.create(
            tipo_pessoa=Cliente.TipoPessoa.FISICA,
            nome="Primeira pessoa",
            documento="529.982.247-25",
        )
        duplicado = Cliente(
            tipo_pessoa=Cliente.TipoPessoa.FISICA,
            nome="Segunda pessoa",
            documento="52998224725",
        )

        with self.assertRaises(ValidationError):
            duplicado.full_clean()

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Cliente.objects.create(
                    tipo_pessoa=Cliente.TipoPessoa.FISICA,
                    nome="Terceira pessoa",
                    documento="52998224725",
                )

    def test_cliente_juridico_nao_aceita_data_de_nascimento(self):
        cliente = Cliente(
            tipo_pessoa=Cliente.TipoPessoa.JURIDICA,
            nome="Empresa Exemplo",
            data_nascimento="2000-01-01",
        )

        with self.assertRaises(ValidationError):
            cliente.full_clean()

    def test_cliente_nao_pode_ser_excluido(self):
        cliente = Cliente.objects.create(
            tipo_pessoa=Cliente.TipoPessoa.FISICA,
            nome="João Silva",
        )

        with self.assertRaises(ValidationError):
            cliente.delete()
        with self.assertRaises(ValidationError):
            Cliente.objects.filter(pk=cliente.pk).delete()

        self.assertTrue(Cliente.objects.filter(pk=cliente.pk).exists())

    def test_contatos_mantem_um_principal(self):
        cliente = Cliente.objects.create(
            tipo_pessoa=Cliente.TipoPessoa.FISICA,
            nome="João Silva",
        )
        primeiro = ContatoCliente.objects.create(
            cliente=cliente,
            tipo=ContatoCliente.Tipo.TELEFONE,
            valor="+55 11 99999-1111",
        )
        segundo = ContatoCliente.objects.create(
            cliente=cliente,
            tipo=ContatoCliente.Tipo.EMAIL,
            valor="joao@example.com",
        )

        self.assertTrue(primeiro.principal)
        self.assertFalse(segundo.principal)

        segundo.principal = True
        segundo.save()
        primeiro.refresh_from_db()
        self.assertFalse(primeiro.principal)
        self.assertTrue(segundo.principal)

        outro_cliente = Cliente.objects.create(
            tipo_pessoa=Cliente.TipoPessoa.FISICA,
            nome="Maria Souza",
        )
        primeiro.cliente = outro_cliente
        with self.assertRaises(ValidationError):
            primeiro.save()
        primeiro.refresh_from_db()

        segundo.principal = False
        with self.assertRaises(ValidationError):
            segundo.save()

        segundo.delete()
        primeiro.refresh_from_db()
        self.assertTrue(primeiro.principal)

    def test_contato_email_deve_ser_valido(self):
        cliente = Cliente.objects.create(
            tipo_pessoa=Cliente.TipoPessoa.FISICA,
            nome="João Silva",
        )
        contato = ContatoCliente(
            cliente=cliente,
            tipo=ContatoCliente.Tipo.EMAIL,
            valor="não-é-email",
        )

        with self.assertRaises(ValidationError):
            contato.full_clean()

    def test_perfis_origem_e_interacoes_se_relacionam_ao_cliente(self):
        usuario = get_user_model().objects.create_user(
            username="funcionario",
            full_name="Funcionário de Vendas",
            password="Secure-test-password-2026",
        )
        perfil = PerfilRelacionamento.objects.get(nome="Interessado")
        origem = OrigemContato.objects.get(nome="Indicação")
        tipo = TipoInteracao.objects.get(nome="Ligação")
        cliente = Cliente.objects.create(
            tipo_pessoa=Cliente.TipoPessoa.FISICA,
            nome="João Silva",
            origem_contato=origem,
        )
        cliente.perfis.add(perfil)
        interacao = InteracaoCliente.objects.create(
            cliente=cliente,
            tipo=tipo,
            responsavel=usuario,
            descricao="Demonstrou interesse em um veículo.",
        )

        self.assertEqual(list(cliente.perfis.all()), [perfil])
        self.assertEqual(cliente.origem_contato, origem)
        self.assertEqual(interacao.cliente, cliente)
        self.assertEqual(interacao.responsavel, usuario)
        self.assertIsNone(interacao.proximo_contato)

    def test_catalogo_inativo_nao_aceita_novos_vinculos(self):
        origem = OrigemContato.objects.get(nome="Indicação")
        tipo = TipoInteracao.objects.get(nome="Ligação")
        cliente = Cliente.objects.create(
            tipo_pessoa=Cliente.TipoPessoa.FISICA,
            nome="João Silva",
            origem_contato=origem,
        )
        interacao = InteracaoCliente.objects.create(
            cliente=cliente,
            tipo=tipo,
            descricao="Contato inicial.",
        )

        origem.ativo = False
        origem.save()
        tipo.ativo = False
        tipo.save()

        cliente.observacoes = "Cadastro atualizado."
        cliente.full_clean()
        interacao.full_clean()

        novo_cliente = Cliente(
            tipo_pessoa=Cliente.TipoPessoa.FISICA,
            nome="Maria Souza",
            origem_contato=origem,
        )
        with self.assertRaises(ValidationError):
            novo_cliente.full_clean()

        nova_interacao = InteracaoCliente(
            cliente=cliente,
            tipo=tipo,
            descricao="Tentativa de novo atendimento.",
        )
        with self.assertRaises(ValidationError):
            nova_interacao.full_clean()


class ClienteAdminTests(TestCase):
    def setUp(self):
        self.administrador = get_user_model().objects.create_user(
            username="administrador",
            full_name="Administrador",
            password="Secure-test-password-2026",
            is_staff=True,
            is_superuser=True,
        )
        self.client.force_login(self.administrador)

    def test_acompanhamento_exibe_ultima_interacao_dos_clientes_ativos(self):
        agora = timezone.now()
        tipo = TipoInteracao.objects.get(nome="Ligação")
        funcionario = get_user_model().objects.create_user(
            username="funcionario",
            full_name="Funcionário Responsável",
            password="Secure-test-password-2026",
        )
        cliente = Cliente.objects.create(
            tipo_pessoa=Cliente.TipoPessoa.FISICA,
            nome="Cliente acompanhado",
        )
        InteracaoCliente.objects.create(
            cliente=cliente,
            tipo=tipo,
            data_hora=agora - timedelta(days=2),
            responsavel=funcionario,
            descricao="Contato anterior.",
            proximo_contato=agora + timedelta(days=2),
        )
        ultima_interacao = InteracaoCliente.objects.create(
            cliente=cliente,
            tipo=tipo,
            data_hora=agora - timedelta(days=1),
            responsavel=funcionario,
            descricao="Contato mais recente.",
        )
        cliente_inativo = Cliente.objects.create(
            tipo_pessoa=Cliente.TipoPessoa.FISICA,
            nome="Cliente inativo",
            ativo=False,
        )
        InteracaoCliente.objects.create(
            cliente=cliente_inativo,
            tipo=tipo,
            data_hora=agora,
            descricao="Não deve aparecer no acompanhamento.",
        )

        url = reverse("admin:clientes_cliente_acompanhamento")
        resposta = self.client.get(url)

        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, "Cliente acompanhado")
        self.assertContains(resposta, "Funcionário Responsável")
        self.assertContains(resposta, "Não definido")
        self.assertNotContains(resposta, "Cliente inativo")
        data_ultima_interacao = timezone.localtime(
            ultima_interacao.data_hora
        ).strftime("%d/%m/%Y %H:%M")
        self.assertContains(resposta, data_ultima_interacao)

        url_cliente = reverse(
            "admin:clientes_cliente_change",
            args=(cliente.pk,),
        )
        self.assertEqual(self.client.get(url_cliente).status_code, 200)

    def test_filtros_de_acompanhamento_por_busca_e_responsavel(self):
        tipo = TipoInteracao.objects.get(nome="Ligação")
        funcionario = get_user_model().objects.create_user(
            username="funcionario",
            full_name="Funcionário Responsável",
            password="Secure-test-password-2026",
        )
        cliente_correspondente = Cliente.objects.create(
            tipo_pessoa=Cliente.TipoPessoa.FISICA,
            nome="Maria Souza",
        )
        InteracaoCliente.objects.create(
            cliente=cliente_correspondente,
            tipo=tipo,
            responsavel=funcionario,
            descricao="Atendimento.",
        )
        Cliente.objects.create(
            tipo_pessoa=Cliente.TipoPessoa.FISICA,
            nome="João Silva",
        )

        resposta = self.client.get(
            reverse("admin:clientes_cliente_acompanhamento"),
            {
                "busca": "Maria",
                "responsavel": str(funcionario.pk),
            },
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, "Maria Souza")
        self.assertNotContains(resposta, "João Silva")

    def test_acompanhamento_filtra_por_periodo_do_ultimo_contato(self):
        tipo = TipoInteracao.objects.get(nome="Ligação")
        agora = timezone.now()
        cliente_recente = Cliente.objects.create(
            tipo_pessoa=Cliente.TipoPessoa.FISICA,
            nome="Contato recente",
        )
        cliente_antigo = Cliente.objects.create(
            tipo_pessoa=Cliente.TipoPessoa.FISICA,
            nome="Contato antigo",
        )
        InteracaoCliente.objects.create(
            cliente=cliente_recente,
            tipo=tipo,
            data_hora=agora - timedelta(days=2),
            descricao="Contato dentro do período.",
        )
        InteracaoCliente.objects.create(
            cliente=cliente_antigo,
            tipo=tipo,
            data_hora=agora - timedelta(days=10),
            descricao="Contato fora do período.",
        )

        resposta = self.client.get(
            reverse("admin:clientes_cliente_acompanhamento"),
            {
                "ultimo_contato_de": timezone.localdate(
                    agora - timedelta(days=5)
                ).isoformat(),
                "ultimo_contato_ate": timezone.localdate(agora).isoformat(),
            },
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, "Contato recente")
        self.assertNotContains(resposta, "Contato antigo")

    def test_lista_filtra_por_responsavel_e_data_do_ultimo_contato(self):
        tipo = TipoInteracao.objects.get(nome="Ligação")
        funcionario = get_user_model().objects.create_user(
            username="funcionario",
            full_name="Funcionário Responsável",
            password="Secure-test-password-2026",
        )
        cliente_com_contato = Cliente.objects.create(
            tipo_pessoa=Cliente.TipoPessoa.FISICA,
            nome="Cliente com contato",
        )
        InteracaoCliente.objects.create(
            cliente=cliente_com_contato,
            tipo=tipo,
            responsavel=funcionario,
            descricao="Contato registrado.",
        )
        Cliente.objects.create(
            tipo_pessoa=Cliente.TipoPessoa.FISICA,
            nome="Cliente sem contato",
        )

        url_lista = reverse("admin:clientes_cliente_changelist")
        resposta_responsavel = self.client.get(
            url_lista,
            {"responsavel_ultimo_contato": str(funcionario.pk)},
        )
        self.assertEqual(resposta_responsavel.status_code, 200)
        self.assertContains(resposta_responsavel, "Cliente com contato")
        self.assertNotContains(resposta_responsavel, "Cliente sem contato")

        resposta_sem_contato = self.client.get(
            url_lista,
            {"data_ultimo_contato": "sem_contato"},
        )
        self.assertEqual(resposta_sem_contato.status_code, 200)
        self.assertContains(resposta_sem_contato, "Cliente sem contato")
        self.assertNotContains(resposta_sem_contato, "Cliente com contato")

    def test_busca_admin_aceita_documento_formatado(self):
        Cliente.objects.create(
            tipo_pessoa=Cliente.TipoPessoa.FISICA,
            nome="João com documento",
            documento="529.982.247-25",
        )

        resposta = self.client.get(
            reverse("admin:clientes_cliente_changelist"),
            {"q": "529.982.247-25"},
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, "João com documento")
        self.assertContains(resposta, "Acompanhamento")

    def test_formularios_preservam_referencias_inativas_existentes(self):
        origem_inativa = OrigemContato.objects.create(
            nome="Origem inativa",
            ativo=False,
        )
        OrigemContato.objects.create(nome="Outra origem inativa", ativo=False)
        cliente = Cliente.objects.create(
            tipo_pessoa=Cliente.TipoPessoa.FISICA,
            nome="Cliente histórico",
            origem_contato=origem_inativa,
        )
        formulario_cliente = ClienteAdminForm(instance=cliente)
        origens_disponiveis = formulario_cliente.fields[
            "origem_contato"
        ].queryset
        self.assertIn(origem_inativa, origens_disponiveis)
        self.assertNotIn(
            OrigemContato.objects.get(nome="Outra origem inativa"),
            origens_disponiveis,
        )

        perfil_inativo = PerfilRelacionamento.objects.create(
            nome="Perfil inativo",
            ativo=False,
        )
        PerfilRelacionamento.objects.create(
            nome="Outro perfil inativo",
            ativo=False,
        )
        vinculo = VinculoPerfilCliente.objects.create(
            cliente=cliente,
            perfil=perfil_inativo,
        )
        formulario_vinculo = VinculoPerfilClienteInlineForm(
            instance=vinculo
        )
        perfis_disponiveis = formulario_vinculo.fields["perfil"].queryset
        self.assertIn(perfil_inativo, perfis_disponiveis)
        self.assertNotIn(
            PerfilRelacionamento.objects.get(nome="Outro perfil inativo"),
            perfis_disponiveis,
        )

        tipo_inativo = TipoInteracao.objects.create(
            nome="Tipo inativo",
            ativo=False,
        )
        TipoInteracao.objects.create(nome="Outro tipo inativo", ativo=False)
        interacao = InteracaoCliente.objects.create(
            cliente=cliente,
            tipo=tipo_inativo,
            descricao="Registro histórico.",
        )
        formulario_interacao = InteracaoClienteInlineForm(
            instance=interacao
        )
        tipos_disponiveis = formulario_interacao.fields["tipo"].queryset
        self.assertIn(tipo_inativo, tipos_disponiveis)
        self.assertNotIn(
            TipoInteracao.objects.get(nome="Outro tipo inativo"),
            tipos_disponiveis,
        )

    def test_cliente_nao_tem_permissao_de_exclusao_no_admin(self):
        cliente = Cliente.objects.create(
            tipo_pessoa=Cliente.TipoPessoa.FISICA,
            nome="João Silva",
        )
        requisicao = RequestFactory().get("/admin/clientes/cliente/")
        requisicao.user = self.administrador

        self.assertFalse(
            ClienteAdmin(Cliente, admin.site).has_delete_permission(
                requisicao,
                cliente,
            )
        )
        for modelo_catalogo in (
            PerfilRelacionamento,
            OrigemContato,
            TipoInteracao,
        ):
            self.assertFalse(
                admin.site._registry[modelo_catalogo].has_delete_permission(
                    requisicao
                )
            )

    def test_acompanhamento_exige_permissao_de_visualizacao(self):
        funcionario = get_user_model().objects.create_user(
            username="sem-permissao",
            full_name="Funcionário sem permissão",
            password="Secure-test-password-2026",
            is_staff=True,
        )
        self.client.force_login(funcionario)

        resposta = self.client.get(
            reverse("admin:clientes_cliente_acompanhamento")
        )

        self.assertEqual(resposta.status_code, 403)

    def test_cadastro_admin_salva_inlines_e_audita_alteracoes(self):
        resposta_inicial = self.client.get(
            reverse("admin:clientes_cliente_add")
        )
        self.assertEqual(resposta_inicial.status_code, 200)

        perfil = PerfilRelacionamento.objects.get(nome="Interessado")
        formularios_inline = {
            formulario_inline.formset.model: formulario_inline.formset
            for formulario_inline in resposta_inicial.context[
                "inline_admin_formsets"
            ]
        }
        dados = {
            "tipo_pessoa": Cliente.TipoPessoa.FISICA,
            "nome": "Cadastro pelo Admin",
            "nome_fantasia": "",
            "documento": "",
            "data_nascimento": "",
            "observacoes": "",
            "origem_contato": "",
            "ativo": "on",
            "_save": "Salvar",
        }
        for modelo, formulario in formularios_inline.items():
            prefixo = formulario.prefix
            total_formularios = (
                1
                if modelo in (ContatoCliente, VinculoPerfilCliente)
                else 0
            )
            dados[f"{prefixo}-TOTAL_FORMS"] = str(total_formularios)
            dados[f"{prefixo}-INITIAL_FORMS"] = str(
                formulario.initial_form_count()
            )
            dados[f"{prefixo}-MIN_NUM_FORMS"] = str(formulario.min_num)
            dados[f"{prefixo}-MAX_NUM_FORMS"] = str(formulario.max_num)

        prefixo_contatos = formularios_inline[ContatoCliente].prefix
        dados[f"{prefixo_contatos}-0-tipo"] = ContatoCliente.Tipo.TELEFONE
        dados[f"{prefixo_contatos}-0-valor"] = "+55 11 99999-1111"
        dados[f"{prefixo_contatos}-0-descricao"] = "Celular"

        prefixo_perfis = formularios_inline[VinculoPerfilCliente].prefix
        dados[f"{prefixo_perfis}-0-perfil"] = str(perfil.pk)

        resposta = self.client.post(
            reverse("admin:clientes_cliente_add"),
            dados,
        )

        self.assertEqual(resposta.status_code, 302)
        cliente = Cliente.objects.get(nome="Cadastro pelo Admin")
        self.assertTrue(cliente.contatos.get().principal)
        self.assertEqual(list(cliente.perfis.all()), [perfil])
        self.assertTrue(
            RegistroAuditoria.objects.filter(
                entidade=Cliente._meta.label,
                identificador=str(cliente.pk),
                acao=RegistroAuditoria.Acao.CRIACAO,
            ).exists()
        )
        self.assertTrue(
            RegistroAuditoria.objects.filter(
                entidade=ContatoCliente._meta.label,
                acao=RegistroAuditoria.Acao.CRIACAO,
            ).exists()
        )
        self.assertTrue(
            RegistroAuditoria.objects.filter(
                entidade=VinculoPerfilCliente._meta.label,
                acao=RegistroAuditoria.Acao.CRIACAO,
            ).exists()
        )


class ClienteApiTests(TestCase):
    def setUp(self):
        self.usuario = get_user_model().objects.create_user(
            username="funcionario-api",
            full_name="Funcionário da API",
            password="Secure-test-password-2026",
        )
        permissoes = Permission.objects.filter(
            content_type__app_label="clientes",
            codename__in=(
                "view_cliente",
                "add_cliente",
                "change_cliente",
                "view_contatocliente",
                "add_contatocliente",
                "change_contatocliente",
                "delete_contatocliente",
                "view_enderecocliente",
                "add_enderecocliente",
                "change_enderecocliente",
                "delete_enderecocliente",
                "view_vinculoperfilcliente",
                "add_vinculoperfilcliente",
                "change_vinculoperfilcliente",
                "delete_vinculoperfilcliente",
                "view_interacaocliente",
                "add_interacaocliente",
                "change_interacaocliente",
                "view_perfilrelacionamento",
                "view_origemcontato",
                "view_tipointeracao",
                "add_perfilrelacionamento",
                "change_perfilrelacionamento",
                "add_origemcontato",
                "change_origemcontato",
                "add_tipointeracao",
                "change_tipointeracao",
            ),
        )
        self.usuario.user_permissions.add(*permissoes)
        self.cliente_api = APIClient()
        self.cliente_api.force_authenticate(self.usuario)

    def criar_cliente(self, nome="Cliente API", **atributos):
        dados = {
            "tipo_pessoa": Cliente.TipoPessoa.FISICA,
            "nome": nome,
        }
        dados.update(atributos)
        return Cliente.objects.create(**dados)

    def test_api_cria_cliente_contato_endereco_e_interacao(self):
        origem = OrigemContato.objects.get(nome="Indicação")
        perfil = PerfilRelacionamento.objects.get(nome="Interessado")
        tipo = TipoInteracao.objects.get(nome="Ligação")
        agora = timezone.now()

        resposta_cliente = self.cliente_api.post(
            "/api/v1/clientes/",
            {
                "tipo_pessoa": Cliente.TipoPessoa.FISICA,
                "nome": "Ana Souza",
                "documento": "529.982.247-25",
                "origem_contato": origem.pk,
                "perfis": [perfil.pk],
            },
            format="json",
        )
        self.assertEqual(resposta_cliente.status_code, 201)
        cliente_id = resposta_cliente.data["id"]
        self.assertEqual(
            resposta_cliente.data["documento"],
            "52998224725",
        )

        resposta_contato = self.cliente_api.post(
            "/api/v1/contatos-clientes/",
            {
                "cliente": cliente_id,
                "tipo": ContatoCliente.Tipo.TELEFONE,
                "valor": "+55 11 99999-1111",
            },
            format="json",
        )
        self.assertEqual(resposta_contato.status_code, 201)
        self.assertTrue(resposta_contato.data["principal"])

        resposta_endereco = self.cliente_api.post(
            "/api/v1/enderecos-clientes/",
            {
                "cliente": cliente_id,
                "cep": "01001-000",
                "rua": "Praça da Sé",
                "numero": "1",
                "cidade": "São Paulo",
                "estado": "SP",
            },
            format="json",
        )
        self.assertEqual(resposta_endereco.status_code, 201)

        resposta_interacao = self.cliente_api.post(
            "/api/v1/interacoes-clientes/",
            {
                "cliente": cliente_id,
                "tipo": tipo.pk,
                "data_hora": agora.isoformat(),
                "responsavel": str(self.usuario.pk),
                "descricao": "Solicitou informações sobre um veículo.",
                "proximo_contato": (
                    agora + timedelta(days=2)
                ).isoformat(),
            },
            format="json",
        )
        self.assertEqual(resposta_interacao.status_code, 201)
        self.assertEqual(
            resposta_interacao.data["responsavel_nome"],
            self.usuario.full_name,
        )

        detalhe = self.cliente_api.get(f"/api/v1/clientes/{cliente_id}/")
        self.assertEqual(detalhe.status_code, 200)
        self.assertEqual(detalhe.data["origem_contato"], origem.pk)
        self.assertEqual(detalhe.data["perfis"], [perfil.pk])
        self.assertEqual(detalhe.data["endereco"]["estado"], "SP")
        self.assertEqual(len(detalhe.data["contatos"]), 1)
        self.assertEqual(len(detalhe.data["interacoes"]), 1)
        self.assertIsNotNone(detalhe.data["ultimo_contato"])
        self.assertIsNotNone(detalhe.data["proximo_contato"])

    def test_filtros_busca_e_pesquisa_por_documento_formatado(self):
        origem = OrigemContato.objects.get(nome="Instagram")
        perfil = PerfilRelacionamento.objects.get(nome="Comprador")
        tipo = TipoInteracao.objects.get(nome="Ligação")
        cliente = self.criar_cliente(
            nome="Cliente filtrado",
            documento="529.982.247-25",
            origem_contato=origem,
        )
        cliente.perfis.add(perfil)
        InteracaoCliente.objects.create(
            cliente=cliente,
            tipo=tipo,
            responsavel=self.usuario,
            descricao="Contato para filtro.",
        )
        hoje = timezone.localdate().isoformat()

        filtros = self.cliente_api.get(
            "/api/v1/clientes/",
            {
                "tipo_pessoa": Cliente.TipoPessoa.FISICA,
                "ativo": "true",
                "perfis": str(perfil.pk),
                "origem_contato": str(origem.pk),
                "responsavel": str(self.usuario.pk),
                "cadastro_de": hoje,
                "cadastro_ate": hoje,
                "ultimo_contato_de": hoje,
                "ultimo_contato_ate": hoje,
            },
        )
        self.assertEqual(filtros.status_code, 200)
        self.assertEqual(filtros.data["count"], 1)

        busca_documento = self.cliente_api.get(
            "/api/v1/clientes/",
            {"search": "529.982.247-25"},
        )
        self.assertEqual(busca_documento.status_code, 200)
        self.assertEqual(busca_documento.data["count"], 1)

    def test_acompanhamento_usa_a_interacao_mais_recente_e_so_clientes_ativos(
        self,
    ):
        tipo = TipoInteracao.objects.get(nome="Ligação")
        agora = timezone.now()
        cliente = self.criar_cliente(nome="Cliente acompanhado")
        InteracaoCliente.objects.create(
            cliente=cliente,
            tipo=tipo,
            data_hora=agora - timedelta(days=2),
            responsavel=self.usuario,
            descricao="Interação anterior.",
            proximo_contato=agora + timedelta(days=1),
        )
        InteracaoCliente.objects.create(
            cliente=cliente,
            tipo=tipo,
            data_hora=agora - timedelta(days=1),
            responsavel=self.usuario,
            descricao="Interação mais recente.",
        )
        inativo = self.criar_cliente(
            nome="Cliente inativo",
            ativo=False,
        )
        InteracaoCliente.objects.create(
            cliente=inativo,
            tipo=tipo,
            descricao="Não deve aparecer.",
        )

        resposta = self.cliente_api.get(
            "/api/v1/clientes/acompanhamento/"
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.data["count"], 1)
        resultado = resposta.data["results"][0]
        self.assertEqual(resultado["nome"], "Cliente acompanhado")
        self.assertIsNone(resultado["proximo_contato"])
        self.assertEqual(
            resultado["responsavel_ultimo_contato"],
            self.usuario.full_name,
        )

    def test_acompanhamento_ordena_proximos_contatos_antes_dos_sem_data(self):
        tipo = TipoInteracao.objects.get(nome="Ligação")
        agora = timezone.now()
        contatos = (
            ("Contato mais distante", agora + timedelta(days=5)),
            ("Contato mais próximo", agora + timedelta(days=1)),
            ("Sem próximo contato", None),
        )
        for nome, proximo_contato in contatos:
            cliente = self.criar_cliente(nome=nome)
            InteracaoCliente.objects.create(
                cliente=cliente,
                tipo=tipo,
                responsavel=self.usuario,
                descricao="Interação para acompanhamento.",
                proximo_contato=proximo_contato,
            )

        resposta = self.cliente_api.get(
            "/api/v1/clientes/acompanhamento/"
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(
            [cliente["nome"] for cliente in resposta.data["results"]],
            [
                "Contato mais próximo",
                "Contato mais distante",
                "Sem próximo contato",
            ],
        )

    def test_catalogos_sao_editaveis_e_inativam_sem_exclusao(self):
        resposta_criacao = self.cliente_api.post(
            "/api/v1/origens-contato/",
            {"nome": "Evento", "ativo": True},
            format="json",
        )
        self.assertEqual(resposta_criacao.status_code, 201)
        origem_id = resposta_criacao.data["id"]

        resposta_edicao = self.cliente_api.patch(
            f"/api/v1/origens-contato/{origem_id}/",
            {"ativo": False},
            format="json",
        )
        self.assertEqual(resposta_edicao.status_code, 200)
        self.assertFalse(resposta_edicao.data["ativo"])

        self.usuario.user_permissions.add(
            Permission.objects.get(
                content_type__app_label="clientes",
                codename="delete_origemcontato",
            )
        )
        resposta_exclusao = self.cliente_api.delete(
            f"/api/v1/origens-contato/{origem_id}/"
        )
        self.assertEqual(resposta_exclusao.status_code, 403)
        self.assertTrue(OrigemContato.objects.filter(pk=origem_id).exists())

    def test_referencias_inativas_sao_preservadas_mas_nao_aceitas_em_novos_vinculos(
        self,
    ):
        origem_atual = OrigemContato.objects.get(nome="Facebook")
        origem_inativa = OrigemContato.objects.create(
            nome="Origem inativa",
            ativo=False,
        )
        perfil_atual = PerfilRelacionamento.objects.get(nome="Vendedor")
        perfil_inativo = PerfilRelacionamento.objects.create(
            nome="Perfil inativo",
            ativo=False,
        )
        tipo_atual = TipoInteracao.objects.get(nome="Visita")
        cliente = self.criar_cliente(
            origem_contato=origem_atual,
        )
        cliente.perfis.add(perfil_atual)
        interacao = InteracaoCliente.objects.create(
            cliente=cliente,
            tipo=tipo_atual,
            descricao="Interação existente.",
        )
        origem_atual.ativo = False
        origem_atual.save()
        perfil_atual.ativo = False
        perfil_atual.save()
        tipo_atual.ativo = False
        tipo_atual.save()

        atualizacao_cliente = self.cliente_api.patch(
            f"/api/v1/clientes/{cliente.pk}/",
            {"observacoes": "Atualização sem trocar referências."},
            format="json",
        )
        self.assertEqual(atualizacao_cliente.status_code, 200)
        self.assertEqual(
            atualizacao_cliente.data["origem_contato"],
            origem_atual.pk,
        )
        self.assertEqual(atualizacao_cliente.data["perfis"], [perfil_atual.pk])

        origem_nao_vinculada = self.cliente_api.patch(
            f"/api/v1/clientes/{cliente.pk}/",
            {"origem_contato": origem_inativa.pk},
            format="json",
        )
        self.assertEqual(origem_nao_vinculada.status_code, 400)
        perfil_nao_vinculado = self.cliente_api.patch(
            f"/api/v1/clientes/{cliente.pk}/",
            {"perfis": [perfil_inativo.pk]},
            format="json",
        )
        self.assertEqual(perfil_nao_vinculado.status_code, 400)

        atualizacao_interacao = self.cliente_api.patch(
            f"/api/v1/interacoes-clientes/{interacao.pk}/",
            {"descricao": "Descrição atualizada."},
            format="json",
        )
        self.assertEqual(atualizacao_interacao.status_code, 200)
        nova_interacao = self.cliente_api.post(
            "/api/v1/interacoes-clientes/",
            {
                "cliente": cliente.pk,
                "tipo": tipo_atual.pk,
                "descricao": "Não pode usar um tipo inativo.",
            },
            format="json",
        )
        self.assertEqual(nova_interacao.status_code, 400)

    def test_contato_principal_e_auditoria_de_sua_troca(self):
        cliente = self.criar_cliente()
        primeiro = self.cliente_api.post(
            "/api/v1/contatos-clientes/",
            {
                "cliente": cliente.pk,
                "tipo": ContatoCliente.Tipo.TELEFONE,
                "valor": "+55 11 99999-2222",
            },
            format="json",
        )
        segundo = self.cliente_api.post(
            "/api/v1/contatos-clientes/",
            {
                "cliente": cliente.pk,
                "tipo": ContatoCliente.Tipo.EMAIL,
                "valor": "cliente@example.com",
                "principal": True,
            },
            format="json",
        )

        self.assertEqual(primeiro.status_code, 201)
        self.assertEqual(segundo.status_code, 201, segundo.data)
        self.assertFalse(
            ContatoCliente.objects.get(pk=primeiro.data["id"]).principal
        )
        self.assertTrue(
            ContatoCliente.objects.get(pk=segundo.data["id"]).principal
        )
        self.assertTrue(
            RegistroAuditoria.objects.filter(
                entidade=ContatoCliente._meta.label,
                acao=RegistroAuditoria.Acao.ALTERACAO,
                identificador=str(primeiro.data["id"]),
            ).exists()
        )

        nao_pode_remover_principal = self.cliente_api.patch(
            f"/api/v1/contatos-clientes/{segundo.data['id']}/",
            {"principal": False},
            format="json",
        )
        self.assertEqual(nao_pode_remover_principal.status_code, 400)

    def test_cliente_nao_pode_ser_excluido_mesmo_com_permissao(self):
        cliente = self.criar_cliente()
        self.usuario.user_permissions.add(
            Permission.objects.get(
                content_type__app_label="clientes",
                codename="delete_cliente",
            )
        )

        resposta = self.cliente_api.delete(
            f"/api/v1/clientes/{cliente.pk}/"
        )

        self.assertEqual(resposta.status_code, 403)
        self.assertTrue(Cliente.objects.filter(pk=cliente.pk).exists())

    def test_api_exige_autenticacao(self):
        self.cliente_api.force_authenticate(user=None)

        resposta = self.cliente_api.get("/api/v1/clientes/")

        self.assertEqual(resposta.status_code, 403)

    def test_api_respeita_permissao_de_visualizacao(self):
        usuario_sem_permissao = get_user_model().objects.create_user(
            username="sem-permissao-api",
            full_name="Usuário sem permissão",
            password="Secure-test-password-2026",
        )
        cliente_api = APIClient()
        cliente_api.force_authenticate(usuario_sem_permissao)

        resposta = cliente_api.get("/api/v1/clientes/")

        self.assertEqual(resposta.status_code, 403)

    def test_api_cria_cliente_com_campos_minimos_e_rejeita_documento_invalido(
        self,
    ):
        resposta_minima = self.cliente_api.post(
            "/api/v1/clientes/",
            {
                "tipo_pessoa": Cliente.TipoPessoa.FISICA,
                "nome": "Cadastro mínimo",
            },
            format="json",
        )
        self.assertEqual(resposta_minima.status_code, 201)

        resposta_documento_invalido = self.cliente_api.post(
            "/api/v1/clientes/",
            {
                "tipo_pessoa": Cliente.TipoPessoa.FISICA,
                "nome": "Documento inválido",
                "documento": "529.982.247-24",
            },
            format="json",
        )

        self.assertEqual(resposta_documento_invalido.status_code, 400)
        self.assertIn("documento", resposta_documento_invalido.data["errors"])

        cliente = self.criar_cliente(nome="Cliente da interação")
        tipo = TipoInteracao.objects.get(nome="Ligação")
        resposta_interacao_sem_descricao = self.cliente_api.post(
            "/api/v1/interacoes-clientes/",
            {
                "cliente": cliente.pk,
                "tipo": tipo.pk,
            },
            format="json",
        )

        self.assertEqual(resposta_interacao_sem_descricao.status_code, 400)
        self.assertIn(
            "descricao",
            resposta_interacao_sem_descricao.data["errors"],
        )
