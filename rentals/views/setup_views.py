from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.urls import reverse
from django.utils import timezone
from ..models import CompanySetupTask, CompanySetupProgress, CompanyTaskCompletion

@login_required
def setup_checklist_view(request):
    """Display the company setup checklist"""
    company = request.user.profile.company
    if not company:
        messages.error(request, "Please create a company profile first.")
        return redirect('create-company')

    # Get or create setup progress
    setup_progress, created = CompanySetupProgress.objects.get_or_create(company=company)

    # Get all active tasks
    required_tasks = CompanySetupTask.objects.filter(
        task_type='required',
        is_active=True
    ).order_by('order')
    
    recommended_tasks = CompanySetupTask.objects.filter(
        task_type='recommended',
        is_active=True
    ).order_by('order')
    
    optional_tasks = CompanySetupTask.objects.filter(
        task_type='optional',
        is_active=True
    ).order_by('order')

    # Get completed tasks
    completed_tasks = setup_progress.completed_tasks.all()
    completed_task_ids = completed_tasks.values_list('id', flat=True)

    context = {
        'setup_progress': setup_progress,
        'required_tasks': required_tasks,
        'recommended_tasks': recommended_tasks,
        'optional_tasks': optional_tasks,
        'completed_task_ids': completed_task_ids,
        'completion_percentage': setup_progress.get_completion_percentage(),
        'next_task': setup_progress.get_next_task(),
    }
    return render(request, 'rentals/setup/checklist.html', context)

@login_required
def mark_task_complete_view(request, task_id):
    """Mark a setup task as complete"""
    if request.method != 'POST':
        return redirect('setup-checklist')

    company = request.user.profile.company
    if not company:
        messages.error(request, "Please create a company profile first.")
        return redirect('create-company')

    task = get_object_or_404(CompanySetupTask, id=task_id, is_active=True)
    setup_progress = CompanySetupProgress.objects.get_or_create(company=company)[0]

    # Check if task is already completed
    if not setup_progress.completed_tasks.filter(id=task.id).exists():
        CompanyTaskCompletion.objects.create(
            setup_progress=setup_progress,
            task=task,
            completed_by=request.user
        )
        messages.success(request, f"Task '{task.name}' marked as complete!")

    return redirect('setup-checklist')

@login_required
def setup_task_detail_view(request, task_id):
    """Display detailed instructions for completing a task"""
    task = get_object_or_404(CompanySetupTask, id=task_id, is_active=True)
    company = request.user.profile.company
    
    if not company:
        messages.error(request, "Please create a company profile first.")
        return redirect('create-company')

    setup_progress = CompanySetupProgress.objects.get_or_create(company=company)[0]
    is_completed = setup_progress.completed_tasks.filter(id=task.id).exists()

    context = {
        'task': task,
        'is_completed': is_completed,
        'completion_url': reverse(task.url_pattern) if task.url_pattern else None,
    }
    return render(request, 'rentals/setup/task_detail.html', context)
