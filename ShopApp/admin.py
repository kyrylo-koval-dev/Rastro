from django.contrib import admin

from .models import (
    Category,
    Order,
    OrderItem,
    Product,
    ProductImage,
    ProductSpec,
    ShippingAddress,
    UserProfile,
)

# Admin inlines expose related images and order records on their parent pages.
CATEGORY_SPECS = {
    'cpu': ['Socket', 'TDP', 'Memory Type'],
    'motherboard': ['Socket', 'Memory Type', 'Memory Slots', 'Form Factor'],
    'ram': ['Memory Type', 'Capacity', 'Frequency'],
    'gpu': ['TDP', 'Length'],
    'storage': ['Interface', 'Capacity', 'Type'],
    'psu': ['Wattage', 'Efficiency', 'Form Factor'],
    'case': ['Form Factor', 'GPU Length', 'PSU Form Factor'],
}


class ProductSpecInline(admin.TabularInline):
    model = ProductSpec
    extra = 3

class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 1


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0


class ShippingAddressInline(admin.StackedInline):
    model = ShippingAddress
    extra = 0


class OrderAdmin(admin.ModelAdmin):
    list_display = ('id', 'user', 'is_paid', 'total_price', 'created_at')
    list_filter = ('is_paid', 'created_at')
    list_editable = ('is_paid',)
    search_fields = ('id', 'user__username', 'user__email')
    readonly_fields = ('created_at',)
    inlines = [OrderItemInline, ShippingAddressInline]


class ShippingAddressAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'phone', 'city', 'postal_code', 'order')
    search_fields = ('full_name', 'phone', 'city', 'postal_code', 'address')


class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'phone')
    search_fields = ('user__username', 'user__email', 'phone')


class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'parent', 'slug')
    list_filter = ('parent',)
    search_fields = ('name',)
    prepopulated_fields = {'slug': ('name',)}


class ProductAdmin(admin.ModelAdmin):
    list_display = ('name', 'category', 'price', 'stock', 'is_available', 'is_featured', 'created_at')
    list_filter = ('category', 'is_available', 'is_featured', 'created_at')
    list_editable = ('price', 'stock', 'is_available', 'is_featured')
    search_fields = ('name', 'description')
    prepopulated_fields = {'slug': ('name',)}
    readonly_fields = ('created_at',)
    inlines = [ProductImageInline, ProductSpecInline]


admin.site.register(Category, CategoryAdmin)
admin.site.register(Product, ProductAdmin)
admin.site.register(Order, OrderAdmin)
admin.site.register(ShippingAddress, ShippingAddressAdmin)
admin.site.register(UserProfile, UserProfileAdmin)