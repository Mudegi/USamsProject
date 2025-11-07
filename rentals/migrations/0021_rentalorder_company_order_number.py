from django.db import migrations, models

def populate_company_order_numbers(apps, schema_editor):
    RentalOrder = apps.get_model('rentals', 'RentalOrder')
    Company = apps.get_model('rentals', 'Company')

    # For each company
    for company in Company.objects.all():
        # Get all orders for this company ordered by ID
        orders = RentalOrder.objects.filter(company=company).order_by('id')
        # Set company_order_number starting from 1
        for index, order in enumerate(orders, 1):
            order.company_order_number = index
            order.save()

class Migration(migrations.Migration):

    dependencies = [
        ('rentals', '0020_systemcomponent_maintenanceevent_systemincident_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='rentalorder',
            name='company_order_number',
            field=models.PositiveIntegerField(default=1),
            preserve_default=False,
        ),
        migrations.RunPython(populate_company_order_numbers),
        migrations.AlterUniqueTogether(
            name='rentalorder',
            unique_together={('company', 'company_order_number')},
        ),
    ]
