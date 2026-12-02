from django.contrib.auth.models import User
from django.db import models


class SavedTutorial(models.Model):
    SKILL_CHOICES = (
        ('beginner', 'Beginner'),
        ('intermediate', 'Intermediate'),
        ('advanced', 'Advanced'),
    )

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='saved_tutorials')
    title = models.CharField(max_length=200)
    skill_level = models.CharField(max_length=20, choices=SKILL_CHOICES, default='beginner')
    reference_image = models.ImageField(upload_to='tutorials/references/', blank=True, null=True)
    analysis = models.JSONField(default=dict, blank=True)
    steps = models.JSONField(default=list, blank=True)
    completed_steps = models.JSONField(default=list, blank=True)
    is_completed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ('-updated_at',)

    def __str__(self):
        return f'{self.title} - {self.user.username}'
