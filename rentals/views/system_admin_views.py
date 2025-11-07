from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import user_passes_test
from django.contrib import messages
from django.utils import timezone
from django.db.models import Count, Q
from ..models import (
    SystemComponent,
    MaintenanceEvent,
    SystemIncident,
    IncidentUpdate
)

def is_admin(user):
    """Check if user is a superuser or staff member"""
    return user.is_authenticated and (user.is_superuser or user.is_staff)

@user_passes_test(is_admin)
def system_dashboard_view(request):
    """Main system management dashboard"""
    # Get component statistics
    components = SystemComponent.objects.filter(is_active=True)
    component_stats = {
        'total': components.count(),
        'operational': components.filter(status='operational').count(),
        'degraded': components.filter(status='degraded').count(),
        'partial_outage': components.filter(status='partial_outage').count(),
        'major_outage': components.filter(status='major_outage').count(),
        'maintenance': components.filter(status='maintenance').count(),
    }

    # Get active incidents
    active_incidents = SystemIncident.objects.filter(
        status__in=['investigating', 'identified', 'monitoring']
    ).select_related().order_by('-started_at')

    # Get upcoming maintenance
    now = timezone.now()
    upcoming_maintenance = MaintenanceEvent.objects.filter(
        Q(status='scheduled') | Q(status='in_progress'),
        end_time__gt=now
    ).select_related().order_by('start_time')

    # Get recent incident updates
    recent_updates = IncidentUpdate.objects.select_related(
        'incident'
    ).order_by('-created_at')[:10]

    context = {
        'component_stats': component_stats,
        'components': components,
        'active_incidents': active_incidents,
        'upcoming_maintenance': upcoming_maintenance,
        'recent_updates': recent_updates,
    }
    return render(request, 'rentals/admin/system/dashboard.html', context)

@user_passes_test(is_admin)
def manage_components_view(request):
    """Manage system components"""
    if request.method == 'POST':
        action = request.POST.get('action')
        component_id = request.POST.get('component_id')
        
        if component_id:
            component = get_object_or_404(SystemComponent, id=component_id)
            
            if action == 'update_status':
                new_status = request.POST.get('status')
                if new_status:
                    component.status = new_status
                    component.save()
                    messages.success(request, f"{component.name} status updated to {component.get_status_display()}")
            
            elif action == 'toggle_active':
                component.is_active = not component.is_active
                component.save()
                status = "activated" if component.is_active else "deactivated"
                messages.success(request, f"{component.name} has been {status}")

    components = SystemComponent.objects.all().order_by('order', 'name')
    context = {
        'components': components,
        'status_choices': SystemComponent._meta.get_field('status').choices,
    }
    return render(request, 'rentals/admin/system/components.html', context)

@user_passes_test(is_admin)
def manage_incidents_view(request):
    """Manage system incidents"""
    if request.method == 'POST':
        action = request.POST.get('action')
        incident_id = request.POST.get('incident_id')
        
        if incident_id:
            incident = get_object_or_404(SystemIncident, id=incident_id)
            
            if action == 'update_status':
                new_status = request.POST.get('status')
                update_message = request.POST.get('message')
                
                if new_status and update_message:
                    incident.status = new_status
                    if new_status == 'resolved' and not incident.resolved_at:
                        incident.resolved_at = timezone.now()
                    incident.save()
                    
                    # Create update
                    IncidentUpdate.objects.create(
                        incident=incident,
                        message=update_message,
                        status=new_status
                    )
                    
                    messages.success(request, f"Incident status updated to {incident.get_status_display()}")

    # Get all incidents with their latest update
    incidents = SystemIncident.objects.prefetch_related(
        'updates', 'components'
    ).order_by('-started_at')

    context = {
        'incidents': incidents,
        'status_choices': SystemIncident._meta.get_field('status').choices,
        'severity_choices': SystemIncident._meta.get_field('severity').choices,
    }
    return render(request, 'rentals/admin/system/incidents.html', context)

@user_passes_test(is_admin)
def manage_maintenance_view(request):
    """Manage maintenance events"""
    if request.method == 'POST':
        action = request.POST.get('action')
        event_id = request.POST.get('event_id')
        
        if event_id:
            event = get_object_or_404(MaintenanceEvent, id=event_id)
            
            if action == 'update_status':
                new_status = request.POST.get('status')
                if new_status:
                    event.status = new_status
                    event.save()
                    messages.success(request, f"Maintenance event status updated to {event.get_status_display()}")
            
            elif action == 'cancel':
                event.status = 'cancelled'
                event.save()
                messages.success(request, "Maintenance event cancelled")

    # Get all maintenance events
    maintenance_events = MaintenanceEvent.objects.prefetch_related(
        'components'
    ).order_by('-start_time')

    context = {
        'maintenance_events': maintenance_events,
        'status_choices': MaintenanceEvent._meta.get_field('status').choices,
    }
    return render(request, 'rentals/admin/system/maintenance.html', context)

@user_passes_test(is_admin)
def system_metrics_view(request):
    """Display system performance metrics"""
    # Get incident statistics
    now = timezone.now()
    thirty_days_ago = now - timezone.timedelta(days=30)
    
    incidents_30d = SystemIncident.objects.filter(
        started_at__gte=thirty_days_ago
    )
    
    incident_stats = {
        'total_30d': incidents_30d.count(),
        'resolved_30d': incidents_30d.filter(status='resolved').count(),
        'avg_resolution_time': incidents_30d.filter(
            status='resolved'
        ).exclude(
            resolved_at__isnull=True
        ).values_list('started_at', 'resolved_at'),
        'by_severity': incidents_30d.values(
            'severity'
        ).annotate(
            count=Count('id')
        ),
    }
    
    # Calculate average resolution time
    if incident_stats['avg_resolution_time']:
        total_minutes = 0
        count = 0
        for start, end in incident_stats['avg_resolution_time']:
            total_minutes += (end - start).total_seconds() / 60
            count += 1
        incident_stats['avg_resolution_time'] = total_minutes / count if count > 0 else 0
    else:
        incident_stats['avg_resolution_time'] = 0

    # Get component uptime
    component_uptime = {}
    for component in SystemComponent.objects.filter(is_active=True):
        downtime_incidents = SystemIncident.objects.filter(
            components=component,
            started_at__gte=thirty_days_ago,
            status__in=['investigating', 'identified', 'monitoring']
        )
        total_downtime = sum(
            (incident.resolved_at or now) - incident.started_at
            for incident in downtime_incidents
        )
        total_minutes = (now - thirty_days_ago).total_seconds() / 60
        uptime_percentage = ((total_minutes - total_downtime.total_seconds() / 60) / total_minutes) * 100
        component_uptime[component.name] = uptime_percentage

    context = {
        'incident_stats': incident_stats,
        'component_uptime': component_uptime,
    }
    return render(request, 'rentals/admin/system/metrics.html', context)
