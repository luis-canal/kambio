from datetime import timedelta

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import RequestFactory, TestCase
from django.urls import reverse
from django.utils import timezone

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
            {"Interessado", "Comprador", "Vendedor", "Consignante"},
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
