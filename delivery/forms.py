from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from .models import CompanyProfile, CourierProfile, Order, Review, Transport, User


class BootstrapMixin:
    """Добавляет Bootstrap-классы всем полям формы."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            css = 'form-select' if isinstance(field.widget, forms.Select) else 'form-control'
            field.widget.attrs['class'] = css


class LoginForm(BootstrapMixin, AuthenticationForm):
    pass


class RegistrationForm(BootstrapMixin, UserCreationForm):
    role = forms.ChoiceField(label="Я регистрируюсь как", choices=User.Role.choices)
    company_name = forms.CharField(label="Название компании", max_length=100, required=False)
    transport = forms.ModelChoiceField(label="Транспорт", queryset=Transport.objects.all(),
                                       required=False)
    company = forms.ModelChoiceField(label="Компания", queryset=CompanyProfile.objects.all(),
                                     required=False, empty_label="— без компании —")
    phone = forms.CharField(label="Телефон", max_length=30, required=False)

    field_order = ['username', 'first_name', 'last_name', 'email', 'role', 'company_name',
                   'transport', 'company', 'phone', 'password1', 'password2']

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ('username', 'first_name', 'last_name', 'email')

    def clean(self):
        cleaned = super().clean()
        role = cleaned.get('role')
        if role == User.Role.COMPANY and not cleaned.get('company_name'):
            self.add_error('company_name', 'Укажите название компании.')
        if role == User.Role.COURIER and not cleaned.get('transport'):
            self.add_error('transport', 'Выберите тип транспорта.')
        return cleaned

    @transaction.atomic
    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = self.cleaned_data['role']
        user.save()

        if user.role == User.Role.COMPANY:
            CompanyProfile.objects.create(
                user=user,
                name=self.cleaned_data['company_name'],
                phone=self.cleaned_data['phone'],
            )
        elif user.role == User.Role.COURIER:
            CourierProfile.objects.create(
                user=user,
                company=self.cleaned_data['company'],
                transport=self.cleaned_data['transport'],
                phone=self.cleaned_data['phone'],
            )
        return user


class OrderForm(BootstrapMixin, forms.ModelForm):
    desired_at = forms.DateTimeField(
        label="Желаемые дата и время",
        required=False,
        widget=forms.DateTimeInput(attrs={'type': 'datetime-local'}, format='%Y-%m-%dT%H:%M'),
        input_formats=['%Y-%m-%dT%H:%M'],
    )

    class Meta:
        model = Order
        fields = ('product', 'quantity', 'pickup_address', 'delivery_address',
                  'desired_at', 'comment')
        widgets = {'comment': forms.Textarea(attrs={'rows': 3})}

    def clean_desired_at(self):
        value = self.cleaned_data.get('desired_at')
        if value and value < timezone.now():
            raise forms.ValidationError('Желаемое время не может быть в прошлом.')
        return value

    def clean(self):
        cleaned = super().clean()
        product = cleaned.get('product')
        quantity = cleaned.get('quantity')
        if product and quantity:
            max_capacity = Transport.objects.aggregate(m=Max('capacity'))['m']
            total = product.weight * quantity
            if max_capacity is not None and total > max_capacity:
                raise forms.ValidationError(
                    f'Слишком тяжёлый груз: {round(total, 2)} кг, '
                    f'а максимум, который может увезти наш транспорт, это {max_capacity} кг.'
                )
        return cleaned


class CompanyProfileForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = CompanyProfile
        fields = ('name', 'phone', 'address', 'description')
        widgets = {'description': forms.Textarea(attrs={'rows': 3})}


class CourierCreateForm(BootstrapMixin, UserCreationForm):
    """Компания создаёт аккаунт курьера: пользователь + профиль курьера."""
    transport = forms.ModelChoiceField(label="Транспорт", queryset=Transport.objects.all())
    phone = forms.CharField(label="Телефон", max_length=30, required=False)

    field_order = ['username', 'first_name', 'last_name', 'email', 'transport', 'phone',
                   'password1', 'password2']

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ('username', 'first_name', 'last_name', 'email')

    @transaction.atomic
    def save(self, company, commit=True):
        user = super().save(commit=False)
        user.role = User.Role.COURIER
        user.save()
        return CourierProfile.objects.create(
            user=user,
            company=company,
            transport=self.cleaned_data['transport'],
            phone=self.cleaned_data['phone'],
        )


class CourierEditForm(BootstrapMixin, forms.ModelForm):
    first_name = forms.CharField(label="Имя", max_length=150, required=False)
    last_name = forms.CharField(label="Фамилия", max_length=150, required=False)
    email = forms.EmailField(label="Email", required=False)

    field_order = ['first_name', 'last_name', 'email', 'transport', 'phone']

    class Meta:
        model = CourierProfile
        fields = ('transport', 'phone')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        user = self.instance.user
        self.fields['first_name'].initial = user.first_name
        self.fields['last_name'].initial = user.last_name
        self.fields['email'].initial = user.email

    @transaction.atomic
    def save(self, commit=True):
        profile = super().save(commit=commit)
        user = profile.user
        user.first_name = self.cleaned_data['first_name']
        user.last_name = self.cleaned_data['last_name']
        user.email = self.cleaned_data['email']
        user.save()
        return profile


class ReviewForm(BootstrapMixin, forms.ModelForm):
    rating = forms.TypedChoiceField(
        label="Оценка курьера",
        choices=[(i, f"{i} из 5") for i in range(5, 0, -1)],
        coerce=int,
    )

    class Meta:
        model = Review
        fields = ('rating', 'text')
        labels = {'text': 'Отзыв (необязательно)'}
        widgets = {'text': forms.Textarea(attrs={'rows': 3})}
