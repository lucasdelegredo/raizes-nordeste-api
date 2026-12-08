"""Models ORM (tabelas do DER). Importar este pacote registra todas as tabelas no metadata,
o que o Alembic usa para gerar as migrations."""
from app.infrastructure.db.models.controle import Auditoria, MovimentacaoFidelidade
from app.infrastructure.db.models.estoque import Estoque, MovimentacaoEstoque
from app.infrastructure.db.models.pedido import ItemPedido, Pagamento, Pedido
from app.infrastructure.db.models.rede import ItemCardapio, Produto, Unidade
from app.infrastructure.db.models.usuario import Consentimento, Usuario

__all__ = [
    "Unidade", "Produto", "ItemCardapio",
    "Usuario", "Consentimento",
    "Estoque", "MovimentacaoEstoque",
    "Pedido", "ItemPedido", "Pagamento",
    "MovimentacaoFidelidade", "Auditoria",
]
