from django.contrib.auth.models import User
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import UserProfile


@receiver(post_save, sender=User)
def create_user_profile(sender, instance, created, **kwargs):
    # Create the related profile automatically for every newly registered user.
    if created:
        UserProfile.objects.create(user=instance)


@receiver(post_save, sender=User)
def save_user_profile(sender, instance, **kwargs):
    # Keep profile changes synchronized when the linked Django user is saved.
    if hasattr(instance, 'profile'):
        profile = instance.profile
        profile.save()
