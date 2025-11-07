from django.shortcuts import render, redirect
from django.contrib.auth import login
from django.contrib.auth.forms import UserCreationForm
from django.contrib import messages
from django.urls import reverse_lazy
from django.views.generic import CreateView
from django.utils import timezone
from django.db import transaction
from django.contrib.auth.models import Permission, Group
from django.contrib.contenttypes.models import ContentType
from ..models import UserProfile, EmailVerificationToken, Company, Employee, Site, Customer, Function
from ..utils.stripe_utils import create_stripe_customer

class SignUpForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        fields = ['username', 'email', 'first_name', 'last_name']

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data['email']
        user.first_name = self.cleaned_data['first_name']
        user.last_name = self.cleaned_data['last_name']
        if commit:
            user.save()
        return user

class SignUpView(CreateView):
    form_class = SignUpForm
    template_name = 'registration/signup.html'
    success_url = reverse_lazy('create-company')

    def form_valid(self, form):
        with transaction.atomic():
            # Check if this is the first user created through signup
            if not UserProfile.objects.exists():
                # Make the first user a superuser and staff member
                user = form.save(commit=False)
                user.is_superuser = True
                user.is_staff = True
                user.save()

                # Create the user profile
                UserProfile.objects.create(
                    user=user,
                    email_verified=False  # Will be verified through email
                )

                # Create an admin group if it doesn't exist
                admin_group, created = Group.objects.get_or_create(name='Admin')

                # Add all permissions for our models
                models = [Company, Employee, Site, Customer, Function, User, Group]
                for model in models:
                    content_type = ContentType.objects.get_for_model(model)
                    permissions = Permission.objects.filter(content_type=content_type)
                    for perm in permissions:
                        admin_group.permissions.add(perm)
                        user.user_permissions.add(perm)

                # Add user to admin group
                user.groups.add(admin_group)
                
                messages.success(
                    self.request,
                    'You have been registered as the system administrator with full permissions. You can access all administrative features from the menu.'
                )
            else:
                # For subsequent users, check if creator is admin
                if not (self.request.user.is_authenticated and self.request.user.is_superuser):
                    messages.error(
                        self.request,
                        'Only administrators can create new user accounts.'
                    )
                    return self.form_invalid(form)
                user = form.save()
                
                # Create the user profile for the new user
                UserProfile.objects.create(
                    user=user,
                    email_verified=False
                )

            # Log the user in if they're not already logged in
            if not self.request.user.is_authenticated:
                login(self.request, user)
        
        # Create verification token and send email
        token = EmailVerificationToken.objects.create(
            user=user,
            expires_at=timezone.now() + timezone.timedelta(days=7)
        )
        
        # Send verification email
        try:
            from .views import send_verification_email
            send_verification_email(user, self.request)
            messages.success(
                self.request,
                'Please check your email to verify your account.'
            )
        except Exception as e:
            # Log the error for debugging
            import logging
            logger = logging.getLogger('rentals')
            logger.error(
                f'Failed to send verification email to {user.email}: {str(e)}',
                extra={'user_id': user.id, 'username': user.username},
                exc_info=True
            )
            messages.warning(
                self.request,
                'Could not send verification email. Please try again later.'
            )
        
        if self.request.user.is_authenticated and self.request.user.is_superuser:
            # If admin is creating user, redirect to user management
            return redirect('manage-users')
        return super().form_valid(form)
