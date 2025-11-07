from django.shortcuts import render
from django.utils import timezone
from django.db.models import Q
from ..models import (
    SystemComponent,
    MaintenanceEvent,
    SystemIncident,
    IncidentUpdate
)

def status_page_view(request):
    """Display system status and incidents"""
    # Get active components
    components = SystemComponent.objects.filter(is_active=True)
    
    # Get overall system status
    system_status = 'operational'
    for component in components:
        if component.status == 'major_outage':
            system_status = 'major_outage'
            break
        elif component.status == 'partial_outage' and system_status != 'major_outage':
            system_status = 'partial_outage'
        elif component.status == 'degraded' and system_status not in ['major_outage', 'partial_outage']:
            system_status = 'degraded'
    
    # Get active incidents
    active_incidents = SystemIncident.objects.filter(
        status__in=['investigating', 'identified', 'monitoring']
    ).prefetch_related('components', 'updates')
    
    # Get scheduled maintenance
    now = timezone.now()
    upcoming_maintenance = MaintenanceEvent.objects.filter(
        Q(status='scheduled') | Q(status='in_progress'),
        end_time__gt=now
    ).prefetch_related('components')
    
    # Get recent incidents (resolved in last 7 days)
    recent_incidents = SystemIncident.objects.filter(
        status='resolved',
        resolved_at__gte=now - timezone.timedelta(days=7)
    ).prefetch_related('components', 'updates')

    context = {
        'components': components,
        'system_status': system_status,
        'active_incidents': active_incidents,
        'upcoming_maintenance': upcoming_maintenance,
        'recent_incidents': recent_incidents,
    }
    return render(request, 'rentals/status/status_page.html', context)

def incident_history_view(request):
    """Display historical incidents"""
    incidents = SystemIncident.objects.all().prefetch_related(
        'components',
        'updates'
    )
    
    # Filter by status
    status = request.GET.get('status')
    if status:
        incidents = incidents.filter(status=status)
    
    # Filter by severity
    severity = request.GET.get('severity')
    if severity:
        incidents = incidents.filter(severity=severity)
    
    # Filter by date range
    start_date = request.GET.get('start_date')
    end_date = request.GET.get('end_date')
    if start_date and end_date:
        incidents = incidents.filter(
            started_at__date__range=[start_date, end_date]
        )

    context = {
        'incidents': incidents,
        'status_choices': SystemIncident._meta.get_field('status').choices,
        'severity_choices': SystemIncident._meta.get_field('severity').choices,
    }
    return render(request, 'rentals/status/incident_history.html', context)

def maintenance_history_view(request):
    """Display maintenance history"""
    maintenance_events = MaintenanceEvent.objects.all().prefetch_related(
        'components'
    )
    
    # Filter by status
    status = request.GET.get('status')
    if status:
        maintenance_events = maintenance_events.filter(status=status)
    
    # Filter by date range
    start_date = request.GET.get('start_date')
    end_date = request.GET.get('end_date')
    if start_date and end_date:
        maintenance_events = maintenance_events.filter(
            start_time__date__range=[start_date, end_date]
        )

    context = {
        'maintenance_events': maintenance_events,
        'status_choices': MaintenanceEvent._meta.get_field('status').choices,
    }
    return render(request, 'rentals/status/maintenance_history.html', context)
