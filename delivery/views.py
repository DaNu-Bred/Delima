from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db.models import F, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import OrderForm, RegistrationForm
from .models import CourierProfile, Order, Product, User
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


# ---------- клиент ----------

@role_required(User.Role.CLIENT)
def client_home(request):
    orders = (Order.objects.filter(client=request.user)
              .select_related('product', 'courier__user'))
    status = request.GET.get('status', '')
    if status in Order.Status.values:
        orders = orders.filter(status=status)
    return render(request, 'delivery/client_orders.html', {
        'orders': orders,
        'statuses': Order.Status.choices,
        'current_status': status,
    })


@role_required(User.Role.CLIENT)
def order_create(request):
    if request.method == 'POST':
        form = OrderForm(request.POST)
        if form.is_valid():
            order = form.save(commit=False)
            order.client = request.user
            order.save()
            messages.success(request, f'Заявка №{order.pk} создана.')
            return redirect('order_detail', pk=order.pk)
    else:
        form = OrderForm()
    return render(request, 'delivery/order_form.html', {'form': form})


@role_required(User.Role.CLIENT)
def order_detail(request, pk):
    order = get_object_or_404(Order, pk=pk, client=request.user)
    return render(request, 'delivery/order_detail.html', {'order': order})


@role_required(User.Role.CLIENT)
@require_POST
def order_cancel(request, pk):
    order = get_object_or_404(Order, pk=pk, client=request.user)
    try:
        order.cancel()
        messages.success(request, 'Заявка отменена.')
    except ValueError as error:
        messages.error(request, str(error))
    return redirect('order_detail', pk=order.pk)


# ---------- курьер ----------

def get_courier(request):
    """Профиль курьера текущего пользователя (или 404, если профиля нет)."""
    return get_object_or_404(CourierProfile.objects.select_related('transport', 'company'),
                             user=request.user)


@role_required(User.Role.COURIER)
def courier_home(request):
    courier = get_courier(request)
    active_orders = courier.orders.filter(
        status__in=[Order.Status.ACCEPTED, Order.Status.IN_TRANSIT]
    ).select_related('product', 'client')

    # свободные заявки, которые курьер может увезти на своём транспорте
    available_orders = (
        Order.objects.filter(status=Order.Status.NEW)
        .annotate(total=F('product__weight') * F('quantity'))
        .filter(total__lte=courier.transport.capacity)
        .select_related('product', 'client')
        .order_by('created_at')
    )
    return render(request, 'delivery/courier_home.html', {
        'courier': courier,
        'active_orders': active_orders,
        'available_orders': available_orders,
    })


@role_required(User.Role.COURIER)
def courier_history(request):
    courier = get_courier(request)
    orders = (courier.orders.filter(status=Order.Status.DELIVERED)
              .select_related('product', 'client', 'review'))
    return render(request, 'delivery/courier_history.html', {
        'courier': courier,
        'orders': orders,
    })


@role_required(User.Role.COURIER)
def courier_order_detail(request, pk):
    courier = get_courier(request)
    # курьер видит либо свою заявку, либо свободную
    order = get_object_or_404(
        Order.objects.select_related('product', 'client', 'courier__user'),
        Q(pk=pk) & (Q(courier=courier) | Q(status=Order.Status.NEW)),
    )
    can_accept = (order.status == Order.Status.NEW
                  and courier.is_available
                  and not courier.is_busy
                  and courier.transport.capacity >= order.total_weight)
    return render(request, 'delivery/courier_order_detail.html', {
        'order': order,
        'courier': courier,
        'can_accept': can_accept,
    })


@role_required(User.Role.COURIER)
@require_POST
def courier_order_action(request, pk, action):
    courier = get_courier(request)
    if action == 'accept':
        order = get_object_or_404(Order, pk=pk)
        success_text = 'Заявка принята в работу.'
        method = lambda: order.accept(courier)
    elif action == 'start':
        order = get_object_or_404(Order, pk=pk, courier=courier)
        success_text = 'Статус изменён: в пути.'
        method = order.start
    elif action == 'deliver':
        order = get_object_or_404(Order, pk=pk, courier=courier)
        success_text = 'Заявка доставлена.'
        method = order.deliver
    else:
        return redirect('courier_home')

    try:
        method()
        messages.success(request, success_text)
    except ValueError as error:
        messages.error(request, str(error))
    return redirect('courier_order_detail', pk=order.pk)


@role_required(User.Role.COURIER)
@require_POST
def courier_toggle_available(request):
    courier = get_courier(request)
    courier.is_available = not courier.is_available
    courier.save()
    messages.success(request, 'Вы доступны для заявок.' if courier.is_available
                     else 'Вы больше не получаете новые заявки.')
    return redirect('courier_home')


# ---------- компания (пока заглушка) ----------

@role_required(User.Role.COMPANY)
def company_home(request):
    return render(request, 'delivery/dashboard.html', {'title': 'Кабинет компании'})