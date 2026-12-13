from django.urls import path
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from .views import MeView, RegisterView

urlpatterns = [
    # POST {"email": "...", "password": "..."} -> {"access": "...", "refresh": "..."}
    path("token/", TokenObtainPairView.as_view(), name="token_obtain_pair"),
    # POST {"refresh": "..."} -> {"access": "..."}
    path("token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    # GET com o header "X-Access-Token: Bearer <access>" -> dados do usuário logado
    path("me/", MeView.as_view(), name="me"),
    # POST {"email", "password", "name", "surname", "cpf"} -> cria a conta de cliente
    path("register/", RegisterView.as_view(), name="register"),
]
