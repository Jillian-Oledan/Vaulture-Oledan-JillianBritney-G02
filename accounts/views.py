import json
from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from .crypto import encrypt_entry, decrypt_entry
from .decorators import role_required
from .forms import RegisterForm, ProfileForm, EntryForm
from .models import User, VaultEntry

def _unlock(request):
    h = request.session.get("dek", "")
    try:
        return bytes.fromhex(h) if h else None
    except ValueError:
        return None

def _session_expired(request):
    logout(request)
    messages.error(request, "Session expired. Please log in again.")
    return redirect("login")

def _decrypt(dek, entry):
    try:
        return json.loads(decrypt_entry(dek, entry.encrypted_data))
    except Exception:
        return None

def _to_int(v):
    v = str(v or "")
    return int(v) if v.isascii() and v.isdigit() and len(v) <= 9 else None

def _flash_errors(request, form):
    for field, errs in form.errors.items():
        label = "" if field == "__all__" else f"{form.fields[field].label or field.replace('_', ' ').title()}: "
        for e in errs:
            messages.error(request, label + e)

def register_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    form = RegisterForm(request.POST or None)
    if request.method == "POST":
        if form.is_valid():
            form.save()
            messages.success(request, "Account created! Please log in.")
            return redirect("login")
        messages.error(request, "Please fix the errors below.")
    return render(request, "accounts/register.html", {"form": form})

def login_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    if request.method == "POST":
        ident = request.POST.get("identifier", "").strip()
        pw = request.POST.get("password", "")
        user = User.objects.filter(username=ident, role=User.ADMIN).first() \
            or User.objects.filter(email__iexact=ident, role=User.CUSTOMER).first()
        if user and user.is_active and user.check_password(pw):
            dek = None
            if user.role == User.CUSTOMER:
                try:
                    dek = user.ensure_master_key(pw)
                except Exception:
                    messages.error(request, "Could not unlock your vault.")
                    return render(request, "accounts/login.html")
            login(request, user)
            if dek is not None:
                request.session["dek"] = dek.hex()
            messages.success(request, f"Welcome, {user.username}!")
            nxt = request.POST.get("next") or request.GET.get("next", "")
            if not url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
                nxt = ""
            return redirect(nxt or "dashboard")
        messages.error(request, "Invalid credentials.")
    return render(request, "accounts/login.html")

def logout_view(request):
    if request.method == "POST":
        request.session.pop("dek", None)
        logout(request)
        messages.success(request, "You have been logged out.")
    return redirect("login")

@login_required
def dashboard_redirect(request):
    return redirect("admin_dashboard" if request.user.role == User.ADMIN else "customer_dashboard")

@role_required("admin")
def admin_dashboard(request):
    counts = User.objects.aggregate(
        total=Count("id"),
        admins=Count("id", filter=Q(role=User.ADMIN)),
        customers=Count("id", filter=Q(role=User.CUSTOMER)))
    return render(request, "dashboards/admin.html", {
        "users": User.objects.order_by("-date_joined"), **counts})

@role_required("customer")
def customer_dashboard(request):
    dek = _unlock(request)
    if dek is None:
        return _session_expired(request)
    entries = [{"entry": e, "data": d} for e in request.user.vault_entries.all()
               if (d := _decrypt(dek, e)) is not None]
    return render(request, "dashboards/customer.html", {"entries": entries})

@role_required("customer")
def entry_form(request):
    dek = _unlock(request)
    if dek is None:
        return _session_expired(request)
    editing = None
    if request.GET.get("edit"):
        pk = _to_int(request.GET["edit"])
        if pk is None:
            raise Http404
        e = get_object_or_404(VaultEntry, pk=pk, user=request.user)
        data = _decrypt(dek, e)
        if data is None:
            messages.error(request, "Could not decrypt this entry.")
            return redirect("customer_dashboard")
        editing = {"entry": e, "data": data}
    if request.method == "POST":
        form = EntryForm(request.POST)
        if form.is_valid():
            c = form.cleaned_data
            blob = encrypt_entry(dek, json.dumps({k: c[k] for k in ("username", "password", "url", "notes")}))
            if editing:
                e = editing["entry"]
                e.title, e.entry_type, e.encrypted_data = c["title"], c["entry_type"], blob
                e.save()
                messages.success(request, "Entry updated.")
            else:
                VaultEntry.objects.create(user=request.user, title=c["title"], entry_type=c["entry_type"], encrypted_data=blob)
                messages.success(request, "Entry added.")
            return redirect("customer_dashboard")
        _flash_errors(request, form)
    return render(request, "dashboards/entry_form.html", {"editing": editing, "posted": request.POST or None})

@role_required("customer")
@require_POST
def entry_delete(request):
    get_object_or_404(VaultEntry, pk=_to_int(request.POST.get("id")), user=request.user).delete()
    messages.success(request, "Entry deleted.")
    return redirect("customer_dashboard")

@role_required("customer")
def entry_detail(request, pk):
    dek = _unlock(request)
    if dek is None:
        return _session_expired(request)
    e = get_object_or_404(VaultEntry, pk=pk, user=request.user)
    if (data := _decrypt(dek, e)) is None:
        messages.error(request, "Could not decrypt entry.")
        return redirect("customer_dashboard")
    return render(request, "dashboards/entry_detail.html", {"entry": e, "data": data})


@role_required("customer")
@require_POST
def delete_account(request):
    user = request.user
    user.vault_entries.all().delete()
    request.session.pop("dek", None)
    logout(request)
    user.delete()
    messages.success(request, "Account deleted.")
    return redirect("login")   


@login_required
def profile_view(request):
    return render(request, "accounts/profile.html")

@login_required
def profile_edit(request):
    form = ProfileForm(request.POST or None, request.FILES or None, instance=request.user)
    if request.method == "POST":
        if form.is_valid():
            form.save()
            messages.success(request, "Profile updated.")
            return redirect("profile")
        messages.error(request, "Please fix the errors below.")
    return render(request, "accounts/profile_edit.html", {"form": form})

@role_required("customer")
@require_POST
def change_master_key(request):
    old, new, new2 = (request.POST.get(k, "") for k in ("old_password", "new_password", "new_password2"))
    u = request.user
    if not u.verify_master_key(old):
        messages.error(request, "Current password is incorrect.")
    elif new != new2:
        messages.error(request, "New passwords don't match.")
    elif new == old:
        messages.error(request, "New password must be different.")
    else:
        try:
            validate_password(new, u)
        except ValidationError as e:
            for m in e.messages:
                messages.error(request, m)
        else:
            with transaction.atomic():
                u.change_master_key(old, new)
                u.set_password(new)
                u.save(update_fields=["password"])
            update_session_auth_hash(request, u)
            messages.success(request, "Password changed.")
    return redirect("profile")

@role_required("customer")
@require_POST
def change_email(request):
    email = request.POST.get("new_email", "").strip().lower()
    try:
        validate_email(email)
    except ValidationError:
        messages.error(request, "Enter a valid email address.")
        return redirect("profile")
    if User.objects.filter(email__iexact=email).exclude(pk=request.user.pk).exists():
        messages.error(request, "That email is already in use.")
    elif not request.user.verify_master_key(request.POST.get("password", "")):
        messages.error(request, "Incorrect password.")
    else:
        request.user.email = email
        request.user.save(update_fields=["email"])
        logout(request)
        messages.success(request, "Email changed. Please log in with your new email.")
        return redirect("login")
    return redirect("profile")   