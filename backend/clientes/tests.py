from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from .models import (
    Cliente,
    ContatoCliente,
    InteracaoCliente,
    OrigemContato,
    PerfilRelacionamento,
    TipoInteracao,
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
