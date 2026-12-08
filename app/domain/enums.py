"""Enums do domínio. Ficam aqui (e não na API ou no ORM) porque são regra de negócio."""
from enum import Enum


class CanalPedido(str, Enum):
    """Canal de origem do pedido: dado de domínio obrigatório (multicanalidade)."""
    APP = "APP"
    TOTEM = "TOTEM"
    BALCAO = "BALCAO"
    PICKUP = "PICKUP"
    WEB = "WEB"


class StatusPedido(str, Enum):
    AGUARDANDO_PAGAMENTO = "AGUARDANDO_PAGAMENTO"
    PAGO = "PAGO"
    EM_PREPARO = "EM_PREPARO"
    PRONTO = "PRONTO"
    ENTREGUE = "ENTREGUE"
    CANCELADO = "CANCELADO"


class Perfil(str, Enum):
    CLIENTE = "CLIENTE"
    ATENDENTE = "ATENDENTE"
    COZINHA = "COZINHA"
    GERENTE = "GERENTE"
    ADMIN = "ADMIN"


class StatusPagamento(str, Enum):
    PENDENTE = "PENDENTE"
    APROVADO = "APROVADO"
    RECUSADO = "RECUSADO"
    ERRO = "ERRO"


class TipoUnidade(str, Enum):
    """Unidades com cozinha completa ou em formato reduzido (cardápio menor)."""
    COMPLETA = "COMPLETA"
    REDUZIDA = "REDUZIDA"


class TipoMovimentacaoEstoque(str, Enum):
    ENTRADA = "ENTRADA"                  # manual (GERENTE/ADMIN)
    SAIDA = "SAIDA"                      # manual (GERENTE/ADMIN): perda, quebra, ajuste
    RESERVA = "RESERVA"                  # sistema: criação do pedido (RN06)
    ESTORNO_RESERVA = "ESTORNO_RESERVA"  # sistema: cancelamento ou 3ª recusa (RN07)


class FinalidadeConsentimento(str, Enum):
    FIDELIDADE = "FIDELIDADE"
    MARKETING = "MARKETING"


class TipoMovimentacaoFidelidade(str, Enum):
    CREDITO = "CREDITO"
    RESGATE = "RESGATE"
