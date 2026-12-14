
from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import User
from django.utils.translation import get_language

from .context_processors import TRANSLATIONS
from .models import ProductReview, ShippingAddress, UserProfile


LABELS = {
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
    # Strip regional suffixes so codes such as "en-us" use the supported "en" translations.
    language = (get_language() or 'en').split('-')[0]

    message = TRANSLATIONS.get(language, TRANSLATIONS['en'])[key]
    return message.format(**values)


def set_labels(form):
    language = (get_language() or 'en').split('-')[0]

    labels = LABELS.get(language, LABELS['en'])

    for field_name in form.fields:
        if field_name in labels:
            form.fields[field_name].label = labels[field_name]


class RastroAuthenticationForm(AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        set_labels(self)


class ShippingAddressForm(forms.ModelForm):
    class Meta:
        model = ShippingAddress
        fields = ['full_name', 'phone', 'city', 'postal_code', 'address']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        set_labels(self)

    def clean_phone(self):
        phone = self.cleaned_data['phone'].strip()
        digits = ''

        # Ignore formatting characters when validating the phone number's length.
        for character in phone:
            if character.isdigit():
                digits += character

        if len(digits) < 7 or len(digits) > 15:
            raise forms.ValidationError(form_message('valid_phone'))

        return phone

    def clean_postal_code(self):
        postal_code = self.cleaned_data['postal_code'].strip()

        if postal_code:
            if len(postal_code) < 3 or len(postal_code) > 20:
                raise forms.ValidationError(
                    form_message('valid_postal_code')
                )

        return postal_code


class ProfileShippingAddressForm(forms.ModelForm):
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

        required_fields = [
            'shipping_full_name',
            'shipping_phone',
            'shipping_city',
            'shipping_address',
        ]

        for field_name in required_fields:
            self.fields[field_name].required = True

        self.fields['shipping_postal_code'].required = False

    def clean_shipping_phone(self):
        phone = self.cleaned_data['shipping_phone'].strip()
        digits = ''

        # Ignore formatting characters when validating the phone number's length.
        for character in phone:
            if character.isdigit():
                digits += character

        if len(digits) < 7 or len(digits) > 15:
            raise forms.ValidationError(form_message('valid_phone'))

        return phone

    def clean_shipping_postal_code(self):
        postal_code = self.cleaned_data['shipping_postal_code'].strip()

        if postal_code:
            if len(postal_code) < 3 or len(postal_code) > 20:
                raise forms.ValidationError(
                    form_message('valid_postal_code')
                )

        return postal_code


class RegistrationForm(UserCreationForm):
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
        # Normalize before checking uniqueness so differently cased addresses match.
        email = self.cleaned_data['email'].strip().lower()

        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(
                'An account with this email address already exists.'
            )

        return email


class ProductReviewForm(forms.ModelForm):
    class Meta:
        model = ProductReview
        fields = ['rating', 'comment']
        widgets = {
            'comment': forms.Textarea(attrs={
                'rows': 4,
                'maxlength': 2000,
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields['rating'].label = form_message('review_rating')

        self.fields['rating'].choices = [
            ('', form_message('review_choose_rating')),
            *ProductReview.RATING_CHOICES,
        ]

        self.fields['comment'].label = form_message('review_comment')
        self.fields['comment'].help_text = form_message(
            'review_comment_help'
        )

    def clean_comment(self):
        comment = self.cleaned_data['comment'].strip()

        if not comment:
            raise forms.ValidationError(
                form_message('review_comment_required')
            )

        return comment


class UserProfileForm(forms.ModelForm):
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

        password1 = cleaned_data.get('new_password1')
        password2 = cleaned_data.get('new_password2')

        if password1 or password2:
            if password1 != password2:
                raise forms.ValidationError(
                    form_message('passwords_mismatch')
                )

            if len(password1) < 8:
                raise forms.ValidationError(
                    form_message('password_min_length', length=8)
                )

        return cleaned_data

    def save(self, commit=True):
        profile = super().save(commit=False)

        # Email and password belong to the related User, not to UserProfile.
        user = profile.user
        user.email = self.cleaned_data['email']

        password = self.cleaned_data.get('new_password1')

        if password:
            user.set_password(password)

        user.save()

        if commit:
            profile.save()

        return profile
