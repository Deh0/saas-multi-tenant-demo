from django.contrib.auth.models import User
from django.urls import include, path
from rest_framework import permissions, routers, serializers, viewsets


class UserSerializer(serializers.HyperlinkedModelSerializer):
    class Meta:
        model = User
        fields = ['url', 'username', 'email', 'is_staff']


class UserViewSet(viewsets.ModelViewSet):
    queryset = User.objects.all()
    serializer_class = UserSerializer
    # Só administradores podem listar/editar usuários.
    permission_classes = [permissions.IsAdminUser]


router = routers.DefaultRouter()
router.register(r'users', UserViewSet)

urlpatterns = [
    path('', include(router.urls)),
    path('catalog/', include('api.v1.catalog.urls')),
]
