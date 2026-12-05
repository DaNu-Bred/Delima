from django.contrib.auth import views as auth_views
from django.urls import path

from . import views
from .forms import LoginForm

urlpatterns = [
    path('', views.home, name='home'),
    path('register/', views.register, name='register'),
    path('login/', auth_views.LoginView.as_view(
        template_name='delivery/login.html',
        authentication_form=LoginForm,
        redirect_authenticated_user=True), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('dashboard/', views.dashboard, name='dashboard'),

    # клиент
    path('client/', views.client_home, name='client_home'),
    path('client/orders/new/', views.order_create, name='order_create'),
    path('client/orders/<int:pk>/', views.order_detail, name='order_detail'),
    path('client/orders/<int:pk>/cancel/', views.order_cancel, name='order_cancel'),

    # курьер
    path('courier/', views.courier_home, name='courier_home'),
    path('courier/history/', views.courier_history, name='courier_history'),
    path('courier/available/', views.courier_toggle_available, name='courier_toggle_available'),
    path('courier/orders/<int:pk>/', views.courier_order_detail, name='courier_order_detail'),
    path('courier/orders/<int:pk>/<str:action>/', views.courier_order_action,
         name='courier_order_action'),

    # компания
    path('company/', views.company_home, name='company_home'),
]