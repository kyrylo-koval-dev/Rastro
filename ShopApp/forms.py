from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import User
from django.utils.translation import get_language
from .context_processors import TRANSLATIONS
from .models import ShippingAddress, UserProfile


LABELS = {
    # Labels are translated by language code to keep forms consistent across locales.
    'en': {
        'username': 'Username',
        'password': 'Password',
        'password1': 'Password',
        'password2': 'Confirm password',
        'email': 'Email',
        'full_name': 'Full name',
        'phone': 'Phone',
        'city': 'City',
        'postal_code': 'Postal code',
        'address': 'Address',
        'avatar': 'Avatar',
        'bio': 'Bio',
        'new_password1': 'New password',
        'new_password2': 'Confirm new password',
        'shipping_full_name': 'Full name for delivery',
        'shipping_phone': 'Delivery phone',
        'shipping_city': 'Delivery city',
        'shipping_postal_code': 'Delivery postal code',
        'shipping_address': 'Delivery address',
    },
    'uk': {
        'username': 'Імʼя користувача',
        'password': 'Пароль',
        'password1': 'Пароль',
        'password2': 'Підтвердіть пароль',
        'email': 'Електронна пошта',
        'full_name': 'Повне імʼя',
        'phone': 'Телефон',
        'city': 'Місто',
        'postal_code': 'Поштовий індекс',
        'address': 'Адреса',
        'avatar': 'Аватар',
        'bio': 'Про себе',
        'new_password1': 'Новий пароль',
        'new_password2': 'Підтвердіть новий пароль',
        'shipping_full_name': 'Імʼя одержувача',
        'shipping_phone': 'Телефон для доставки',
        'shipping_city': 'Місто доставки',
        'shipping_postal_code': 'Поштовий індекс доставки',
        'shipping_address': 'Адреса доставки',
    },
    'fr': {
        'username': 'Nom d’utilisateur',
        'password': 'Mot de passe',
        'password1': 'Mot de passe',
        'password2': 'Confirmer le mot de passe',
        'email': 'E-mail',
        'full_name': 'Nom complet',
        'phone': 'Téléphone',
        'city': 'Ville',
        'postal_code': 'Code postal',
        'address': 'Adresse',
        'avatar': 'Avatar',
        'bio': 'À propos',
        'new_password1': 'Nouveau mot de passe',
        'new_password2': 'Confirmer le mot de passe',
        'shipping_full_name': 'Nom du destinataire',
        'shipping_phone': 'Téléphone de livraison',
        'shipping_city': 'Ville de livraison',
        'shipping_postal_code': 'Code postal de livraison',
        'shipping_address': 'Adresse de livraison',
    },
    'de': {
        'username': 'Benutzername',
        'password': 'Passwort',
        'password1': 'Passwort',
        'password2': 'Passwort bestätigen',
        'email': 'E-Mail',
        'full_name': 'Vollständiger Name',
        'phone': 'Telefon',
        'city': 'Stadt',
        'postal_code': 'Postleitzahl',
        'address': 'Adresse',
        'avatar': 'Avatar',
        'bio': 'Biografie',
        'new_password1': 'Neues Passwort',
        'new_password2': 'Neues Passwort bestätigen',
        'shipping_full_name': 'Liefername',
        'shipping_phone': 'Liefertelefon',
        'shipping_city': 'Lieferstadt',
        'shipping_postal_code': 'Lieferpostleitzahl',
        'shipping_address': 'Lieferadresse',
    },
    'es': {
        'username': 'Nombre de usuario',
        'password': 'Contraseña',
        'password1': 'Contraseña',
        'password2': 'Confirmar contraseña',
        'email': 'Correo',
        'full_name': 'Nombre completo',
        'phone': 'Teléfono',
        'city': 'Ciudad',
        'postal_code': 'Código postal',
        'address': 'Dirección',
        'avatar': 'Avatar',
        'bio': 'Biografía',
        'new_password1': 'Nueva contraseña',
        'new_password2': 'Confirmar nueva contraseña',
        'shipping_full_name': 'Nombre del destinatario',
        'shipping_phone': 'Teléfono de entrega',
        'shipping_city': 'Ciudad de entrega',
        'shipping_postal_code': 'Código postal de entrega',
        'shipping_address': 'Dirección de entrega',
    },
}


def form_message(key, **values):
    language = (get_language() or 'en').split('-')[0]
    message = TRANSLATIONS.get(language, TRANSLATIONS['en'])[key]
    return message.format(**values)


def set_labels(form):
    # Apply the best available translation for the current Django language.
    lang = get_language()
    if lang:
        lang = lang.split('-')[0]
    else:
        lang = 'en'

    if lang in LABELS:
        lang_labels = LABELS[lang]
    else:
        lang_labels = LABELS['en']

    for name in form.fields:
        if name in lang_labels:
            form.fields[name].label = lang_labels[name]


class RastroAuthenticationForm(AuthenticationForm):
    # Authentication uses the project's localized labels.
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        set_labels(self)


class ShippingAddressForm(forms.ModelForm):
    # Shipping data is validated before it is attached to an order.
    class Meta:
        model = ShippingAddress
        fields = ['full_name', 'phone', 'city', 'postal_code', 'address']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        set_labels(self)

    def clean_phone(self):
        # Accept formatted phone numbers but require a valid digit count.
        phone = self.cleaned_data['phone'].strip()
        digits = ''
        for ch in phone:
            if ch.isdigit():
                digits = digits + ch
        if len(digits) < 7 or len(digits) > 15:
            raise forms.ValidationError(form_message('valid_phone'))
        return phone

    def clean_postal_code(self):
        # Postal codes are optional, but supplied values must have a reasonable length.
        postal_code = self.cleaned_data['postal_code'].strip()
        if postal_code:
            if len(postal_code) < 3 or len(postal_code) > 20:
                raise forms.ValidationError(form_message('valid_postal_code'))
        return postal_code


class ProfileShippingAddressForm(forms.ModelForm):
    # Store a reusable delivery destination directly on the signed-in user's profile.
    class Meta:
        model = UserProfile
        fields = [
            'shipping_full_name',
            'shipping_phone',
            'shipping_city',
            'shipping_postal_code',
            'shipping_address',
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        set_labels(self)
        for field_name in (
            'shipping_full_name',
            'shipping_phone',
            'shipping_city',
            'shipping_address',
        ):
            self.fields[field_name].required = True
        self.fields['shipping_postal_code'].required = False

    def clean_shipping_phone(self):
        phone = self.cleaned_data['shipping_phone'].strip()
        digits = ''.join(character for character in phone if character.isdigit())
        if len(digits) < 7 or len(digits) > 15:
            raise forms.ValidationError(form_message('valid_phone'))
        return phone

    def clean_shipping_postal_code(self):
        postal_code = self.cleaned_data['shipping_postal_code'].strip()
        if postal_code and not 3 <= len(postal_code) <= 20:
            raise forms.ValidationError(form_message('valid_postal_code'))
        return postal_code


class RegistrationForm(UserCreationForm):
    # The registration form adds the required email field to Django's user form.
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={
            'autocomplete': 'email',
            'placeholder': 'player@example.com',
        }),
    )

    class Meta:
        model = User
        fields = ['username', 'email', 'password1', 'password2']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        set_labels(self)
        self.fields['username'].widget.attrs.update({
            'autocomplete': 'username',
            'placeholder': 'player_name',
        })
        self.fields['password1'].widget.attrs.update({
            'autocomplete': 'new-password',
            'placeholder': 'Create a strong password',
        })
        self.fields['password2'].widget.attrs.update({
            'autocomplete': 'new-password',
            'placeholder': 'Repeat your password',
        })

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(
                'An account with this email address already exists.'
            )
        return email


class UserProfileForm(forms.ModelForm):
    # Profile editing also manages the email and optional password update.
    email = forms.EmailField(required=True)
    new_password1 = forms.CharField(
        label='New password',
        required=False,
        widget=forms.PasswordInput,
    )
    new_password2 = forms.CharField(
        label='Confirm new password',
        required=False,
        widget=forms.PasswordInput,
    )

    class Meta:
        model = UserProfile
        fields = ['avatar', 'phone', 'bio']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.user_id:
            self.fields['email'].initial = self.instance.user.email
        set_labels(self)

    def clean(self):
        cleaned_data = super().clean()
        p1 = cleaned_data.get('new_password1')
        p2 = cleaned_data.get('new_password2')
        if p1 or p2:
            if p1 != p2:
                raise forms.ValidationError(form_message('passwords_mismatch'))
            if len(p1) < 8:
                raise forms.ValidationError(
                    form_message('password_min_length', length=8))
        return cleaned_data

    def save(self, commit=True):
        profile = super().save(commit=False)
        user = profile.user
        user.email = self.cleaned_data['email']
        password = self.cleaned_data.get('new_password1')
        if password:
            user.set_password(password)
        user.save()
        if commit:
            profile.save()
        return profile
