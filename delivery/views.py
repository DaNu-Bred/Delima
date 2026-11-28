from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from .forms import RegistrationForm
from .models import Product, User
from .permissions import role_required


def home(request):
    return render(request, 'delivery/home.html', {'products': Product.objects.all()})


def register(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
    if request.method == 'POST':
        form = RegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, 'Регистрация прошла успешно.')
            return redirect('dashboard')
    else:
        form = RegistrationForm()
    return render(request, 'delivery/register.html', {'form': form})


@login_required
def dashboard(request):
    """Перенаправляет пользователя в кабинет, соответствующий его роли."""
    user = request.user
    if user.is_superuser:
        return redirect('admin:index')
    if user.role == User.Role.CLIENT:
        return redirect('client_home')
    if user.role == User.Role.COURIER:
        return redirect('courier_home')
    return redirect('company_home')


@role_required(User.Role.CLIENT)
def client_home(request):
    return render(request, 'delivery/dashboard.html', {'title': 'Кабинет клиента'})


@role_required(User.Role.COURIER)
def courier_home(request):
    return render(request, 'delivery/dashboard.html', {'title': 'Кабинет курьера'})


@role_required(User.Role.COMPANY)
def company_home(request):
    return render(request, 'delivery/dashboard.html', {'title': 'Кабинет компании'})