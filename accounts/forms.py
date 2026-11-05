from django import forms
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password

from portfolio.models import Specialty, StudentProfile


class RegistrationForm(forms.ModelForm):

    password1 = forms.CharField(
        label="Пароль",
        widget=forms.PasswordInput(attrs={
            "class": "form-input",
            "placeholder": "Придумайте пароль"
        })
    )

    password2 = forms.CharField(
        label="Повторите пароль",
        widget=forms.PasswordInput(attrs={
            "class": "form-input",
            "placeholder": "Повторите пароль"
        })
    )

    specialty = forms.ModelChoiceField(
        queryset=Specialty.objects.filter(is_active=True),
        required=False,
        label="Специальность",
        empty_label="Выберите специальность"
    )

    course = forms.ChoiceField(
        choices=[
            ("", "Выберите курс"),
            ("1", "1 курс"),
            ("2", "2 курс"),
            ("3", "3 курс"),
            ("4", "4 курс"),
        ],
        required=False,
        label="Курс"
    )

    group_name = forms.CharField(
        max_length=50,
        required=False,
        label="Группа"
    )

    class Meta:
        model = User

        fields = [
            "first_name",
            "last_name",
            "username",
            "email",
        ]

        labels = {
            "first_name": "Имя",
            "last_name": "Фамилия",
            "username": "Логин",
            "email": "Электронная почта",
        }

        widgets = {
            "first_name": forms.TextInput(attrs={
                "class": "form-input",
                "placeholder": "Ваше имя"
            }),

            "last_name": forms.TextInput(attrs={
                "class": "form-input",
                "placeholder": "Ваша фамилия"
            }),

            "username": forms.TextInput(attrs={
                "class": "form-input",
                "placeholder": "Придумайте логин"
            }),

            "email": forms.EmailInput(attrs={
                "class": "form-input",
                "placeholder": "example@mail.com"
            }),
        }

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()

        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(
                "Пользователь с такой почтой уже существует."
            )

        return email

    def clean_password1(self):
        password = self.cleaned_data["password1"]
        validate_password(password)
        return password

    def clean(self):
        cleaned_data = super().clean()

        password1 = cleaned_data.get("password1")
        password2 = cleaned_data.get("password2")

        if password1 and password2 and password1 != password2:
            self.add_error(
                "password2",
                "Пароли не совпадают."
            )

        return cleaned_data

    def save(self, commit=True):
        user = super().save(commit=False)

        user.set_password(self.cleaned_data["password1"])

        if commit:
            user.save()

            profile, created = StudentProfile.objects.get_or_create(
                user=user
            )

            profile.specialty = self.cleaned_data.get("specialty")

            course = self.cleaned_data.get("course")
            profile.course = int(course) if course else None

            profile.group_name = self.cleaned_data.get("group_name", "")

            profile.save()

        return user