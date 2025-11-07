from django.shortcuts import render, get_object_or_404
from django.db.models import Q
from django.contrib.auth.decorators import login_required
import markdown
from ..models import HelpCategory, HelpArticle, FAQ

def help_center_view(request):
    """Display the help center homepage"""
    categories = HelpCategory.objects.all()
    featured_articles = HelpArticle.objects.filter(is_published=True, is_featured=True)
    popular_faqs = FAQ.objects.filter(is_published=True)[:5]

    context = {
        'categories': categories,
        'featured_articles': featured_articles,
        'popular_faqs': popular_faqs,
    }
    return render(request, 'rentals/help/help_center.html', context)

def help_category_view(request, category_slug):
    """Display all articles in a category"""
    category = get_object_or_404(HelpCategory, slug=category_slug)
    articles = category.articles.filter(is_published=True)
    faqs = category.faqs.filter(is_published=True)

    context = {
        'category': category,
        'articles': articles,
        'faqs': faqs,
    }
    return render(request, 'rentals/help/category.html', context)

def help_article_view(request, category_slug, article_slug):
    """Display a single help article"""
    article = get_object_or_404(
        HelpArticle,
        category__slug=category_slug,
        slug=article_slug,
        is_published=True
    )
    
    # Convert markdown to HTML
    html_content = markdown.markdown(
        article.content,
        extensions=['extra', 'codehilite', 'toc']
    )
    
    context = {
        'article': article,
        'html_content': html_content,
        'related_articles': article.related_articles.filter(is_published=True),
    }
    return render(request, 'rentals/help/article.html', context)

def faq_list_view(request):
    """Display all FAQs grouped by category"""
    categories = HelpCategory.objects.prefetch_related(
        'faqs'
    ).filter(faqs__is_published=True).distinct()

    context = {
        'categories': categories,
    }
    return render(request, 'rentals/help/faq_list.html', context)

def help_search_view(request):
    """Search help articles and FAQs"""
    query = request.GET.get('q', '')
    
    if query:
        articles = HelpArticle.objects.filter(
            Q(title__icontains=query) |
            Q(content__icontains=query) |
            Q(keywords__icontains=query),
            is_published=True
        )
        
        faqs = FAQ.objects.filter(
            Q(question__icontains=query) |
            Q(answer__icontains=query),
            is_published=True
        )
    else:
        articles = HelpArticle.objects.none()
        faqs = FAQ.objects.none()

    context = {
        'query': query,
        'articles': articles,
        'faqs': faqs,
    }
    return render(request, 'rentals/help/search_results.html', context)
