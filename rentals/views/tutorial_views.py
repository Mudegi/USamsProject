from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.urls import reverse
from django.utils import timezone
from ..models import TutorialStep, TutorialProgress

@login_required
def get_tutorial_step(request):
    """Get the next tutorial step for the current page"""
    current_url = request.GET.get('current_url')
    if not current_url:
        return JsonResponse({'error': 'No URL provided'}, status=400)

    # Get or create tutorial progress
    progress, created = TutorialProgress.objects.get_or_create(user=request.user)
    
    if progress.is_completed:
        return JsonResponse({'completed': True})

    # Get the next step for this page
    next_step = progress.get_next_step()
    if not next_step or next_step.page_url != current_url:
        return JsonResponse({'no_step': True})

    return JsonResponse({
        'step': {
            'id': next_step.id,
            'title': next_step.title,
            'description': next_step.description,
            'target_element': next_step.target_element,
            'position': next_step.position,
        }
    })

@login_required
def mark_step_complete(request, step_id):
    """Mark a tutorial step as complete"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Invalid method'}, status=405)

    step = get_object_or_404(TutorialStep, id=step_id, is_active=True)
    progress = TutorialProgress.objects.get_or_create(user=request.user)[0]
    
    progress.mark_step_complete(step)
    
    next_step = progress.get_next_step()
    if next_step:
        return JsonResponse({
            'success': True,
            'next_step': {
                'id': next_step.id,
                'url': reverse(next_step.page_url),
            }
        })
    
    return JsonResponse({
        'success': True,
        'completed': True
    })

@login_required
def skip_tutorial(request):
    """Skip the tutorial entirely"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Invalid method'}, status=405)

    progress = TutorialProgress.objects.get_or_create(user=request.user)[0]
    progress.is_completed = True
    progress.completed_at = timezone.now()
    progress.save()

    return JsonResponse({'success': True})

@login_required
def restart_tutorial(request):
    """Restart the tutorial from the beginning"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Invalid method'}, status=405)

    progress = TutorialProgress.objects.get_or_create(user=request.user)[0]
    progress.completed_steps.clear()
    progress.is_completed = False
    progress.completed_at = None
    progress.last_step = None
    progress.save()

    # Get the first step
    first_step = TutorialStep.objects.filter(is_active=True).order_by('order').first()
    if first_step:
        return JsonResponse({
            'success': True,
            'first_step': {
                'url': reverse(first_step.page_url)
            }
        })
    
    return JsonResponse({'success': True})
