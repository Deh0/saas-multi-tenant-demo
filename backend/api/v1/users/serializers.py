from django.contrib.auth import get_user_model
from rest_framework import serializers


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = get_user_model()
        fields = ["id", "email", "name", "surname", "cpf", "phone_number", "is_staff"]
        read_only_fields = ["id", "is_staff"]
