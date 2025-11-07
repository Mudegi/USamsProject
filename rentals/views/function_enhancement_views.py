"""
Views for function enhancement features:
- Dispatch items/assets
- Expense tracking
- Revenue tracking
- Checklist management
- Completion summary
- Templates
- Activity timeline
- Signatures
"""
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils import timezone
from decimal import Decimal

from ..models import (
    Function, FunctionItemAssignment, FunctionExpense, FunctionChecklistItem,
    FunctionTemplate, FunctionTemplateItem, FunctionActivity, FunctionSignature,
    Company, Item, SerializedAsset
)
from ..forms import (
    FunctionExpenseForm, FunctionChecklistItemForm, FunctionRevenueForm,
    FunctionCompletionForm, FunctionTemplateForm, FunctionTemplateItemForm,
    FunctionSignatureForm
)
from ..services import (
    log_function_activity, dispatch_function_items, record_function_revenue
)
from .views import get_user_company


# --- DISPATCH VIEWS ---

@login_required
def function_dispatch_items_view(request, function_id):
    """Dispatch items/assets to a function"""
    user_company = get_user_company(request)
    function = get_object_or_404(Function, pk=function_id, company=user_company)
    
    if request.method == 'POST':
        assignment_ids = request.POST.getlist('assignment_ids')
        if assignment_ids:
            dispatched_items = dispatch_function_items(function, assignment_ids, request.user)
            messages.success(request, f'Successfully dispatched {len(dispatched_items)} item(s).')
        else:
            messages.warning(request, 'No items selected for dispatch.')
        return redirect('function-detail', function_id=function.id)
    
    # Get booked items that can be dispatched
    bookable_items = FunctionItemAssignment.objects.filter(
        function=function,
        company=user_company,
        status='booked'
    ).select_related('item', 'asset')
    
    context = {
        'function': function,
        'bookable_items': bookable_items
    }
    return render(request, 'rentals/function_dispatch_items.html', context)


# --- EXPENSE VIEWS ---

@login_required
def function_add_expense_view(request, function_id):
    """Add an expense to a function"""
    user_company = get_user_company(request)
    function = get_object_or_404(Function, pk=function_id, company=user_company)
    
    if request.method == 'POST':
        form = FunctionExpenseForm(request.POST)
        if form.is_valid():
            expense = form.save(commit=False)
            expense.company = user_company
            expense.function = function
            expense.created_by = request.user
            expense.save()
            
            # Log activity
            log_function_activity(
                function,
                'expense_recorded',
                f"Expense recorded: {expense.description} - ${expense.amount}",
                request.user
            )
            
            messages.success(request, 'Expense recorded successfully.')
            return redirect('function-detail', function_id=function.id)
    else:
        form = FunctionExpenseForm()
    
    context = {
        'function': function,
        'form': form
    }
    return render(request, 'rentals/function_add_expense.html', context)

@login_required
def function_delete_expense_view(request, function_id, expense_id):
    """Delete an expense"""
    user_company = get_user_company(request)
    function = get_object_or_404(Function, pk=function_id, company=user_company)
    expense = get_object_or_404(FunctionExpense, pk=expense_id, function=function, company=user_company)
    
    if request.method == 'POST':
        expense.delete()
        messages.success(request, 'Expense deleted successfully.')
    return redirect('function-detail', function_id=function.id)


# --- REVENUE VIEWS ---

@login_required
def function_record_revenue_view(request, function_id):
    """Record revenue for a function"""
    user_company = get_user_company(request)
    function = get_object_or_404(Function, pk=function_id, company=user_company)
    
    if request.method == 'POST':
        form = FunctionRevenueForm(request.POST)
        if form.is_valid():
            amount = form.cleaned_data['amount']
            payment_method = form.cleaned_data['payment_method']
            payment_date = form.cleaned_data['payment_date']
            reference_number = form.cleaned_data.get('reference_number', '')
            notes = form.cleaned_data.get('notes', '')
            
            record_function_revenue(
                function,
                amount,
                payment_method=payment_method,
                payment_date=payment_date,
                reference_number=reference_number,
                notes=notes,
                user=request.user
            )
            
            messages.success(request, f'Revenue of ${amount} recorded successfully.')
            return redirect('function-detail', function_id=function.id)
    else:
        form = FunctionRevenueForm()
    
    context = {
        'function': function,
        'form': form
    }
    return render(request, 'rentals/function_record_revenue.html', context)


# --- CHECKLIST VIEWS ---

@login_required
def function_add_checklist_item_view(request, function_id):
    """Add a checklist item to a function"""
    user_company = get_user_company(request)
    function = get_object_or_404(Function, pk=function_id, company=user_company)
    
    if request.method == 'POST':
        form = FunctionChecklistItemForm(request.POST)
        if form.is_valid():
            checklist_item = form.save(commit=False)
            checklist_item.company = user_company
            checklist_item.function = function
            checklist_item.save()
            
            messages.success(request, 'Checklist item added successfully.')
            return redirect('function-detail', function_id=function.id)
    else:
        form = FunctionChecklistItemForm()
    
    context = {
        'function': function,
        'form': form
    }
    return render(request, 'rentals/function_add_checklist_item.html', context)

@login_required
def function_toggle_checklist_item_view(request, function_id, checklist_id):
    """Toggle checklist item completion"""
    user_company = get_user_company(request)
    function = get_object_or_404(Function, pk=function_id, company=user_company)
    checklist_item = get_object_or_404(FunctionChecklistItem, pk=checklist_id, function=function, company=user_company)
    
    checklist_item.is_completed = not checklist_item.is_completed
    if checklist_item.is_completed:
        checklist_item.completed_at = timezone.now()
        checklist_item.completed_by = request.user
    else:
        checklist_item.completed_at = None
        checklist_item.completed_by = None
    checklist_item.save()
    
    messages.success(request, f'Checklist item marked as {"completed" if checklist_item.is_completed else "incomplete"}.')
    return redirect('function-detail', function_id=function.id)

@login_required
def function_delete_checklist_item_view(request, function_id, checklist_id):
    """Delete a checklist item"""
    user_company = get_user_company(request)
    function = get_object_or_404(Function, pk=function_id, company=user_company)
    checklist_item = get_object_or_404(FunctionChecklistItem, pk=checklist_id, function=function, company=user_company)
    
    if request.method == 'POST':
        checklist_item.delete()
        messages.success(request, 'Checklist item deleted successfully.')
    return redirect('function-detail', function_id=function.id)


# --- COMPLETION VIEWS ---

@login_required
def function_completion_view(request, function_id):
    """Mark function as complete and add completion summary"""
    user_company = get_user_company(request)
    function = get_object_or_404(Function, pk=function_id, company=user_company)
    
    if request.method == 'POST':
        form = FunctionCompletionForm(request.POST, instance=function)
        if form.is_valid():
            function = form.save()
            function.status = 'Completed'
            function.save()
            
            # Log activity
            log_function_activity(
                function,
                'status_changed',
                'Function marked as completed',
                request.user
            )
            
            messages.success(request, 'Function marked as completed.')
            return redirect('function-detail', function_id=function.id)
    else:
        form = FunctionCompletionForm(instance=function)
    
    context = {
        'function': function,
        'form': form
    }
    return render(request, 'rentals/function_completion.html', context)


# --- TEMPLATE VIEWS ---

@login_required
def function_template_list_view(request):
    """List all function templates"""
    user_company = get_user_company(request)
    templates = FunctionTemplate.objects.filter(company=user_company, is_active=True).order_by('name')
    
    context = {
        'templates': templates
    }
    return render(request, 'rentals/function_template_list.html', context)

@login_required
def function_template_create_view(request):
    """Create a new function template"""
    user_company = get_user_company(request)
    
    if request.method == 'POST':
        form = FunctionTemplateForm(request.POST)
        if form.is_valid():
            template = form.save(commit=False)
            template.company = user_company
            template.save()
            messages.success(request, 'Template created successfully.')
            return redirect('function-template-detail', template_id=template.id)
    else:
        form = FunctionTemplateForm()
    
    context = {
        'form': form
    }
    return render(request, 'rentals/function_template_form.html', context)

@login_required
def function_template_detail_view(request, template_id):
    """View and manage a function template"""
    user_company = get_user_company(request)
    template = get_object_or_404(FunctionTemplate, pk=template_id, company=user_company)
    template_items = template.template_items.all().select_related('item', 'asset')
    
    context = {
        'template': template,
        'template_items': template_items
    }
    return render(request, 'rentals/function_template_detail.html', context)

@login_required
def function_template_add_item_view(request, template_id):
    """Add an item/asset to a template"""
    user_company = get_user_company(request)
    template = get_object_or_404(FunctionTemplate, pk=template_id, company=user_company)
    
    if request.method == 'POST':
        form = FunctionTemplateItemForm(request.POST, company=user_company)
        if form.is_valid():
            template_item = form.save(commit=False)
            template_item.template = template
            template_item.save()
            messages.success(request, 'Item added to template successfully.')
            return redirect('function-template-detail', template_id=template.id)
    else:
        form = FunctionTemplateItemForm(company=user_company)
    
    context = {
        'template': template,
        'form': form
    }
    return render(request, 'rentals/function_template_add_item.html', context)

@login_required
def function_template_delete_item_view(request, template_id, item_id):
    """Remove an item from a template"""
    user_company = get_user_company(request)
    template = get_object_or_404(FunctionTemplate, pk=template_id, company=user_company)
    template_item = get_object_or_404(FunctionTemplateItem, pk=item_id, template=template)
    
    if request.method == 'POST':
        template_item.delete()
        messages.success(request, 'Item removed from template successfully.')
    return redirect('function-template-detail', template_id=template.id)

@login_required
def function_create_from_template_view(request, template_id):
    """Create a function from a template"""
    user_company = get_user_company(request)
    template = get_object_or_404(FunctionTemplate, pk=template_id, company=user_company)
    
    if request.method == 'POST':
        # Create function from template
        function = Function.objects.create(
            company=user_company,
            name=request.POST.get('name'),
            date=request.POST.get('date'),
            time=request.POST.get('time') or template.default_time,
            location=request.POST.get('location') or template.default_location,
            client_name=request.POST.get('client_name'),
            client_contact=request.POST.get('client_contact'),
            notes=request.POST.get('notes') or template.default_notes,
            template_name=template.name
        )
        
        # Add items/assets from template
        for template_item in template.template_items.all():
            FunctionItemAssignment.objects.create(
                company=user_company,
                function=function,
                item_type=template_item.item_type,
                item=template_item.item,
                asset=template_item.asset,
                quantity=template_item.quantity,
                notes=template_item.notes,
                status='booked'
            )
        
        messages.success(request, f'Function created from template "{template.name}" successfully.')
        return redirect('function-detail', function_id=function.id)
    
    context = {
        'template': template
    }
    return render(request, 'rentals/function_create_from_template.html', context)


# --- SIGNATURE VIEWS ---

@login_required
def function_add_signature_view(request, function_id):
    """Add a signature/confirmation to a function"""
    user_company = get_user_company(request)
    function = get_object_or_404(Function, pk=function_id, company=user_company)
    
    if request.method == 'POST':
        form = FunctionSignatureForm(request.POST)
        if form.is_valid():
            signature = form.save(commit=False)
            signature.company = user_company
            signature.function = function
            signature.signed_by_user = request.user
            signature.save()
            
            messages.success(request, 'Signature recorded successfully.')
            return redirect('function-detail', function_id=function.id)
    else:
        form = FunctionSignatureForm()
    
    context = {
        'function': function,
        'form': form
    }
    return render(request, 'rentals/function_add_signature.html', context)

