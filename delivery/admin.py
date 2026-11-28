from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import (CompanyProfile, CourierProfile, Order, Product, Review,
                     Transport, User)


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (('Роль', {'fields': ('role',)}),)
    list_display = ('username', 'email', 'role', 'is_staff')


@admin.register(Transport)
class TransportAdmin(admin.ModelAdmin):
    list_display = ('name', 'speed', 'capacity')


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ('name', 'weight')


@admin.register(CompanyProfile)
class CompanyProfileAdmin(admin.ModelAdmin):
    list_display = ('name', 'user', 'phone')


@admin.register(CourierProfile)
class CourierProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'company', 'transport', 'is_available')


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ('id', 'client', 'product', 'quantity', 'status', 'courier', 'price', 'created_at')
    list_filter = ('status',)


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ('order', 'rating', 'created_at')