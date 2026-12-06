from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db.models import Avg, Count, F, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_POST

from .forms import (CompanyProfileForm, CourierCreateForm, CourierEditForm, OrderForm,
                    RegistrationForm, ReviewForm)
from .models import CompanyProfile, CourierProfile, Order, Product, Review, Transport, User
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
              .select_related('product', 'courier__user', 'review'))

    status = request.GET.get('status', '')
    if status in Order.Status.values:
        orders = orders.filter(status=status)

    courier_id = request.GET.get('courier', '')
    if courier_id.isdigit():
        orders = orders.filter(courier_id=courier_id)

    date_from = request.GET.get('date_from', '')
    date_to = request.GET.get('date_to', '')
    if parse_date(date_from):
        orders = orders.filter(created_at__date__gte=parse_date(date_from))
    if parse_date(date_to):
        orders = orders.filter(created_at__date__lte=parse_date(date_to))

    couriers = (CourierProfile.objects.filter(orders__client=request.user)
                .distinct().select_related('user'))

    return render(request, 'delivery/client_orders.html', {
        'orders': orders,
        'statuses': Order.Status.choices,
        'couriers': couriers,
        'current_status': status,
        'current_courier': courier_id,
        'date_from': date_from,
        'date_to': date_to,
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


@role_required(User.Role.CLIENT)
def order_review(request, pk):
    order = get_object_or_404(Order, pk=pk, client=request.user)
    if not order.can_be_reviewed:
        messages.error(request, 'Оценить можно только доставленную заявку, и только один раз.')
        return redirect('order_detail', pk=order.pk)

    if request.method == 'POST':
        form = ReviewForm(request.POST)
        if form.is_valid():
            review = form.save(commit=False)
            review.order = order
            review.save()
            messages.success(request, 'Спасибо за оценку!')
            return redirect('order_detail', pk=order.pk)
    else:
        form = ReviewForm()
    return render(request, 'delivery/review_form.html', {'form': form, 'order': order})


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


# ---------- компания ----------

def get_company(request):
    """Профиль компании текущего пользователя (или 404, если профиля нет)."""
    return get_object_or_404(CompanyProfile, user=request.user)


@role_required(User.Role.COMPANY)
def company_home(request):
    company = get_company(request)
    company_orders = Order.objects.filter(courier__company=company)
    delivered = company_orders.filter(status=Order.Status.DELIVERED)
    stats = {
        'couriers': company.couriers.count(),
        'delivered': delivered.count(),
        'active': company_orders.filter(
            status__in=[Order.Status.ACCEPTED, Order.Status.IN_TRANSIT]).count(),
        'revenue': delivered.aggregate(total=Sum('price'))['total'] or 0,
        'avg_rating': Review.objects.filter(
            order__courier__company=company).aggregate(avg=Avg('rating'))['avg'],
        'new_orders': Order.objects.filter(status=Order.Status.NEW).count(),
    }
    return render(request, 'delivery/company_home.html', {'company': company, 'stats': stats})


@role_required(User.Role.COMPANY)
def company_profile(request):
    company = get_company(request)
    if request.method == 'POST':
        form = CompanyProfileForm(request.POST, instance=company)
        if form.is_valid():
            form.save()
            messages.success(request, 'Профиль компании сохранён.')
            return redirect('company_home')
    else:
        form = CompanyProfileForm(instance=company)
    return render(request, 'delivery/company_profile.html', {'form': form})


@role_required(User.Role.COMPANY)
def company_couriers(request):
    company = get_company(request)
    active_statuses = [Order.Status.ACCEPTED, Order.Status.IN_TRANSIT]
    couriers = (company.couriers.select_related('user', 'transport')
                .annotate(
                    completed=Count('orders', filter=Q(orders__status=Order.Status.DELIVERED)),
                    active_count=Count('orders', filter=Q(orders__status__in=active_statuses)),
                    avg_rating=Avg('orders__review__rating'))
                .order_by('user__username'))

    transport_id = request.GET.get('transport', '')
    if transport_id.isdigit():
        couriers = couriers.filter(transport_id=transport_id)

    status = request.GET.get('status', '')
    if status == 'available':
        couriers = couriers.filter(is_available=True, active_count=0)
    elif status == 'busy':
        couriers = couriers.filter(active_count__gt=0)
    elif status == 'inactive':
        couriers = couriers.filter(is_available=False)

    return render(request, 'delivery/company_couriers.html', {
        'couriers': couriers,
        'transports': Transport.objects.all(),
        'status_choices': [('available', 'Доступен'), ('busy', 'Занят'),
                           ('inactive', 'Неактивен')],
        'current_transport': transport_id,
        'current_status': status,
    })


@role_required(User.Role.COMPANY)
def company_courier_create(request):
    company = get_company(request)
    if request.method == 'POST':
        form = CourierCreateForm(request.POST)
        if form.is_valid():
            form.save(company)
            messages.success(request, 'Курьер добавлен.')
            return redirect('company_couriers')
    else:
        form = CourierCreateForm()
    return render(request, 'delivery/company_courier_form.html', {
        'form': form, 'title': 'Новый курьер', 'submit_label': 'Добавить'})


@role_required(User.Role.COMPANY)
def company_courier_edit(request, pk):
    company = get_company(request)
    courier = get_object_or_404(company.couriers.select_related('user'), pk=pk)
    if request.method == 'POST':
        form = CourierEditForm(request.POST, instance=courier)
        if form.is_valid():
            form.save()
            messages.success(request, 'Данные курьера сохранены.')
            return redirect('company_couriers')
    else:
        form = CourierEditForm(instance=courier)
    return render(request, 'delivery/company_courier_form.html', {
        'form': form, 'title': 'Редактирование курьера', 'submit_label': 'Сохранить'})


@role_required(User.Role.COMPANY)
@require_POST
def company_courier_delete(request, pk):
    company = get_company(request)
    courier = get_object_or_404(company.couriers.select_related('user'), pk=pk)
    if courier.is_busy:
        messages.error(request, 'Нельзя удалить курьера, у которого есть активная заявка.')
    else:
        courier.user.delete()
        messages.success(request, 'Курьер удалён.')
    return redirect('company_couriers')


@role_required(User.Role.COMPANY)
def company_orders(request):
    company = get_company(request)
    orders = (Order.objects.filter(courier__company=company)
              .select_related('product', 'client', 'courier__user'))

    status = request.GET.get('status', '')
    if status in Order.Status.values:
        orders = orders.filter(status=status)
    courier_id = request.GET.get('courier', '')
    if courier_id.isdigit():
        orders = orders.filter(courier_id=courier_id)

    new_orders = (Order.objects.filter(status=Order.Status.NEW)
                  .select_related('product', 'client').order_by('created_at'))
    statuses = [(Order.Status.ACCEPTED.value, 'Принята'),
                (Order.Status.IN_TRANSIT.value, 'В пути'),
                (Order.Status.DELIVERED.value, 'Доставлена')]

    return render(request, 'delivery/company_orders.html', {
        'orders': orders,
        'new_orders': new_orders,
        'couriers': company.couriers.select_related('user', 'transport'),
        'available_couriers': company.couriers.filter(is_available=True)
                                      .select_related('user', 'transport'),
        'statuses': statuses,
        'current_status': status,
        'current_courier': courier_id,
    })


@role_required(User.Role.COMPANY)
@require_POST
def company_order_assign(request, pk):
    company = get_company(request)
    order = get_object_or_404(Order, pk=pk)
    courier_id = request.POST.get('courier', '')
    courier = company.couriers.filter(pk=courier_id).first() if courier_id.isdigit() else None
    if courier is None:
        messages.error(request, 'Выберите курьера из списка.')
        return redirect('company_orders')
    try:
        order.accept(courier)
        messages.success(request, f'Заявка №{order.pk} назначена курьеру {courier}.')
    except ValueError as error:
        messages.error(request, str(error))
    return redirect('company_orders')
