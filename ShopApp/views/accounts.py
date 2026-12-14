from django.contrib.auth import login, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from ..context_processors import get_translation
from ..forms import (
    ProfileShippingAddressForm,
    RegistrationForm,
    UserProfileForm,
)
from ..models import UserProfile


def register(request):
    if request.method == 'POST':
        form = RegistrationForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            user.email = form.cleaned_data['email']
            user.save()
            login(request, user)
            return redirect('profile')
    else:
        form = RegistrationForm()
    return render(request, 'ShopApp/register.html', {'form': form})


def get_profile(user):
    profile, _ = UserProfile.objects.get_or_create(user=user)
    return profile


def handle_profile_form(request, profile):
    """
    Process profile submissions shared by the profile and profile-edit pages.

    Returns the form and whether it was saved.
    """
    if request.method == 'POST':
        form = UserProfileForm(request.POST, request.FILES, instance=profile)
        if form.is_valid():
            form.save()
            # Keep the current session valid when the submitted form changes the password.
            update_session_auth_hash(request, request.user)
            return form, True
        return form, False
    return UserProfileForm(instance=profile), False


@login_required
def profile_edit(request):
    profile = get_profile(request.user)
    form, saved = handle_profile_form(request, profile)
    if saved:
        return redirect('profile')
    return render(request, 'ShopApp/profile_edit.html', {'form': form, 'profile': profile})


@login_required
def profile(request):
    profile = get_profile(request.user)
    form, saved = handle_profile_form(request, profile)
    if saved:
        return redirect('profile')

    orders = request.user.orders.prefetch_related(
        'items__product').order_by('-created_at')
    for order in orders:
        order.localized_status = get_translation(
            request, f'order_status_{order.status}')

    return render(request, 'ShopApp/profile.html', {
        'profile': profile,
        'form': form,
        'orders': orders,
        'has_saved_shipping_address': has_saved_shipping_address(profile),
    })


def has_saved_shipping_address(profile):
    return all((
        profile.shipping_full_name.strip(),
        profile.shipping_phone.strip(),
        profile.shipping_city.strip(),
        profile.shipping_address.strip(),
    ))


def get_address_from_profile(profile):
    return {
        'full_name': profile.shipping_full_name,
        'phone': profile.shipping_phone,
        'city': profile.shipping_city,
        'postal_code': profile.shipping_postal_code,
        'address': profile.shipping_address,
    }


def save_address_to_profile(profile, address):
    profile.shipping_full_name = address['full_name']
    profile.shipping_phone = address['phone']
    profile.shipping_city = address['city']
    profile.shipping_postal_code = address['postal_code']
    profile.shipping_address = address['address']
    profile.save(update_fields=[
        'shipping_full_name',
        'shipping_phone',
        'shipping_city',
        'shipping_postal_code',
        'shipping_address',
    ])


@login_required
def profile_shipping(request):
    profile = get_profile(request.user)
    if request.method == 'POST':
        form = ProfileShippingAddressForm(request.POST, instance=profile)
        if form.is_valid():
            form.save()
            return redirect('profile')
    else:
        form = ProfileShippingAddressForm(instance=profile)
    return render(request, 'ShopApp/profile_shipping.html', {
        'form': form,
        'profile': profile,
    })


def shipping_form(request):
    return redirect('profile_shipping')
