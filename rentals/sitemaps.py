from django.contrib.sitemaps import Sitemap
from django.urls import reverse
from .models import Company, Item, SerializedAsset


class PublicCatalogSitemap(Sitemap):
    """Sitemap for public catalog pages"""
    changefreq = "weekly"
    priority = 0.8
    
    def items(self):
        # Return all companies with public bookings enabled
        return Company.objects.filter(public_bookings_enabled=True, is_active=True)
    
    def location(self, company):
        return reverse('public-catalog', kwargs={'company_slug': company.public_slug})
    
    def lastmod(self, company):
        # Return current time as last modification
        from django.utils import timezone
        return timezone.now()


class PublicItemSitemap(Sitemap):
    """Sitemap for individual item pages"""
    changefreq = "monthly"
    priority = 0.6
    
    def items(self):
        # Return all items from companies with public bookings enabled
        companies = Company.objects.filter(public_bookings_enabled=True, is_active=True)
        return Item.objects.filter(company__in=companies)
    
    def location(self, item):
        return reverse('public-item-detail', kwargs={
            'company_slug': item.company.public_slug,
            'item_id': item.id
        })


class PublicBookingSitemap(Sitemap):
    """Sitemap for booking pages"""
    changefreq = "monthly"
    priority = 0.7
    
    def items(self):
        return Company.objects.filter(public_bookings_enabled=True, is_active=True)
    
    def location(self, company):
        return reverse('public-booking', kwargs={'company_slug': company.public_slug})

