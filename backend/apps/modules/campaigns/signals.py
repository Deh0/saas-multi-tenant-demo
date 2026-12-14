from django.db.models.signals import m2m_changed, post_delete, post_save
from django.dispatch import receiver

from .models import Campanha
from .services import limpar_cache


@receiver(post_save, sender=Campanha)
@receiver(post_delete, sender=Campanha)
@receiver(m2m_changed, sender=Campanha.products.through)
@receiver(m2m_changed, sender=Campanha.collections.through)
def _limpar(**kwargs):
    limpar_cache()
