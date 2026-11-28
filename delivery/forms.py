from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.db import transaction

from .models import CompanyProfile, CourierProfile, Transport, User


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