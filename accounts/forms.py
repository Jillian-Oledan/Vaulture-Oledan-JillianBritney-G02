from django import forms
from django.contrib.auth.password_validation import validate_password
from django.core.validators import URLValidator
from django.db import transaction
from .models import User, VaultEntry

class RegisterForm(forms.ModelForm):
    first_name = forms.CharField(required=True)
    last_name = forms.CharField(required=True)
    email = forms.EmailField(required=True)
    master_password = forms.CharField(widget=forms.PasswordInput, required=True, label="Master Password")
    master_password_confirm = forms.CharField(widget=forms.PasswordInput, required=True, label="Confirm Master Password")

    class Meta:
        model = User
        fields = ["first_name", "last_name", "username", "email"]

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError("This email is already registered.")
        return email

    def clean_master_password_confirm(self):
        master_password = self.cleaned_data.get("master_password")
        master_password_confirm = self.cleaned_data.get("master_password_confirm")

        if master_password != master_password_confirm:
            raise forms.ValidationError("The two master password fields didn't match.")
        return master_password_confirm

    def clean_master_password(self):
        pw = self.cleaned_data["master_password"]
        validate_password(pw)
        return pw

    @transaction.atomic
    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = User.CUSTOMER
        user.set_password(self.cleaned_data["master_password"])
        if commit:
            user.save()
        user.set_master_key_material(self.cleaned_data["master_password"])
        return user

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["master_password"])
        if commit:
            user.save()
        
        user.set_master_key_material(self.cleaned_data["master_password"])
        return user



class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["first_name", "last_name", "email", "contact_number", "photo"]

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("This email is already in use.")
        return email

    

class EntryForm(forms.Form):
    title = forms.CharField(max_length=100)
    entry_type = forms.ChoiceField(choices=VaultEntry.TYPES)
    username = forms.CharField(max_length=150, required=False)
    password = forms.CharField(max_length=256, required=False, strip=False)
    url = forms.CharField(max_length=300, required=False)
    notes = forms.CharField(max_length=2000, required=False)

    def clean_url(self):
        url = self.cleaned_data["url"].strip()
        if url and not url.lower().startswith(("http://", "https://")):
            url = "https://" + url
        if url:
            try:
                URLValidator(schemes=["http", "https"])(url)
            except forms.ValidationError:
                raise forms.ValidationError("Enter a valid URL.")
        return url

    def clean(self):
        c = super().clean()
        if c.get("entry_type") == "login" and not c.get("password"):
            self.add_error("password", "A login entry needs a password.")
        if c.get("entry_type") == "note" and not c.get("notes"):
            self.add_error("notes", "A secure note needs some content.")
        return c   