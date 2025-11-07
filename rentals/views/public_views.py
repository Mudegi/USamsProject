# Add this import at the top with other imports
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.units import inch
from io import BytesIO
from django.http import HttpResponse

# Add this function after public_booking_confirmation_view
def generate_booking_receipt_pdf(request, company_slug, booking_id):
    """
    Generate and download a PDF receipt for a booking deposit payment
    """
    company = get_object_or_404(Company, public_slug=company_slug, public_bookings_enabled=True, is_active=True)
    booking = get_object_or_404(Booking, id=booking_id, company=company)
    
    # Create a BytesIO buffer to receive PDF data
    buffer = BytesIO()
    
    # Create the PDF object
    doc = SimpleDocTemplate(buffer, pagesize=letter, rightMargin=72, leftMargin=72, topMargin=72, bottomMargin=18)
    
    # Container for the 'Flowable' objects
    elements = []
    
    # Define styles
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontSize=24,
        textColor=colors.HexColor('#667eea'),
        spaceAfter=30,
        alignment=1,  # Center alignment
    )
    
    heading_style = ParagraphStyle(
        'CustomHeading',
        parent=styles['Heading2'],
        fontSize=14,
        textColor=colors.HexColor('#333333'),
        spaceAfter=12,
    )
    
    normal_style = styles['Normal']
    normal_style.fontSize = 10
    
    # Company Logo (if available)
    if company.logo:
        try:
            logo_path = company.logo.path
            if os.path.exists(logo_path):
                logo = Image(logo_path, width=2*inch, height=0.8*inch)
                elements.append(logo)
                elements.append(Spacer(1, 0.2*inch))
        except:
            pass
    
    # Title
    elements.append(Paragraph("DEPOSIT PAYMENT RECEIPT", title_style))
    elements.append(Spacer(1, 0.3*inch))
    
    # Company Information
    company_info = [
        [Paragraph(f"<b>{company.name}</b>", normal_style)],
    ]
    if company.address:
        company_info.append([Paragraph(company.address, normal_style)])
    if company.phone:
        company_info.append([Paragraph(f"Phone: {company.phone}", normal_style)])
    if company.email:
        company_info.append([Paragraph(f"Email: {company.email}", normal_style)])
    
    company_table = Table(company_info, colWidths=[6*inch])
    company_table.setStyle(TableStyle([
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
    ]))
    elements.append(company_table)
    elements.append(Spacer(1, 0.3*inch))
    
    # Receipt Details
    receipt_data = [
        ['Receipt Number:', booking.booking_number],
        ['Date:', booking.created_at.strftime('%B %d, %Y %I:%M %p')],
        ['Booking ID:', f"BK-{booking.id}"],
    ]
    
    if booking.customer:
        receipt_data.append(['Customer Name:', booking.customer.name])
        if booking.customer.contact_info:
            receipt_data.append(['Contact:', booking.customer.contact_info])
    
    receipt_table = Table(receipt_data, colWidths=[2*inch, 4*inch])
    receipt_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#f5f5f5')),
        ('TEXTCOLOR', (0, 0), (-1, -1), colors.black),
        ('ALIGN', (0, 0), (0, -1), 'LEFT'),
        ('ALIGN', (1, 0), (1, -1), 'LEFT'),
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('FONTNAME', (1, 0), (1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, -1), 10),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
    ]))
    elements.append(receipt_table)
    elements.append(Spacer(1, 0.3*inch))
    
    # Booking Items
    elements.append(Paragraph("<b>BOOKED ITEMS</b>", heading_style))
    
    # Get currency symbol
    currency_symbol = '$'
    if booking.currency:
        from ..templatetags.currency_filters import CURRENCY_SYMBOLS
        currency_symbol = CURRENCY_SYMBOLS.get(booking.currency, '$')
    
    # Table data for items
    items_data = [['Item/Asset', 'Quantity', 'Daily Rate', 'Days', 'Subtotal']]
    
    for line_item in booking.bookinglineitem_set.all():
        item_name = "Unknown"
        if line_item.item_type == 'item' and line_item.item:
            item_name = line_item.item.name
        elif line_item.item_type == 'asset' and line_item.asset:
            item_name = f"{line_item.asset.name} (Serial: {line_item.asset.serial_number})"
        
        quantity = line_item.quantity
        daily_rate = float(line_item.daily_rate_at_booking)
        days = int(line_item.estimated_rental_days)
        subtotal = float(line_item.estimated_line_total)
        
        items_data.append([
            item_name,
            str(quantity),
            f"{currency_symbol}{daily_rate:,.2f}",
            str(days),
            f"{currency_symbol}{subtotal:,.2f}"
        ])
    
    items_table = Table(items_data, colWidths=[2.5*inch, 0.8*inch, 1*inch, 0.7*inch, 1*inch])
    items_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#667eea')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('ALIGN', (1, 0), (1, -1), 'CENTER'),
        ('ALIGN', (2, 0), (-1, -1), 'RIGHT'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 10),
        ('FONTSIZE', (0, 1), (-1, -1), 9),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f9f9f9')]),
    ]))
    elements.append(items_table)
    elements.append(Spacer(1, 0.3*inch))
    
    # Payment Summary
    elements.append(Paragraph("<b>PAYMENT SUMMARY</b>", heading_style))
    
    # Get payment method name
    payment_method_name = "Not Paid"
    if booking.deposit_paid:
        # Get the income record to find payment method
        income = Income.objects.filter(booking=booking, income_source='booking_payment').first()
        if income:
            payment_method_map = {
                'stripe': 'Credit/Debit Card (Stripe)',
                'flutterwave': 'Flutterwave',
                'paypal': 'PayPal',
                'mtn_mobile_money': 'MTN Mobile Money',
                'airtel_money': 'Airtel Money',
                'cash': 'Cash',
                'bank_transfer': 'Bank Transfer',
            }
            payment_method_name = payment_method_map.get(income.payment_method, income.get_payment_method_display())
        else:
            payment_method_name = "Deposit Paid"
    
    summary_data = [
        ['Subtotal:', f"{currency_symbol}{float(booking.estimated_total_cost):,.2f}"],
        ['Deposit Percentage:', f"{company.deposit_percentage}%"],
        ['Deposit Amount:', f"<b>{currency_symbol}{float(booking.deposit_amount):,.2f}</b>"],
        ['Payment Method:', payment_method_name],
    ]
    
    if booking.deposit_paid_date:
        summary_data.append(['Payment Date:', booking.deposit_paid_date.strftime('%B %d, %Y %I:%M %p')])
    
    summary_data.append(['Remaining Balance:', f"{currency_symbol}{float(booking.estimated_total_cost - booking.deposit_amount):,.2f}"])
    
    summary_table = Table(summary_data, colWidths=[2.5*inch, 3.5*inch])
    summary_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#f5f5f5')),
        ('TEXTCOLOR', (0, 0), (-1, -1), colors.black),
        ('ALIGN', (0, 0), (0, -1), 'LEFT'),
        ('ALIGN', (1, 0), (1, -1), 'RIGHT'),
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('FONTNAME', (1, 0), (1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, -1), 10),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
    ]))
    elements.append(summary_table)
    elements.append(Spacer(1, 0.3*inch))
    
    # Booking Dates
    elements.append(Paragraph("<b>BOOKING DETAILS</b>", heading_style))
    dates_data = [
        ['Pickup Date:', booking.pickup_date.strftime('%B %d, %Y') if booking.pickup_date else 'Not set'],
        ['Return Date:', booking.return_date.strftime('%B %d, %Y') if booking.return_date else 'Not set'],
        ['Rental Days:', f"{booking.estimated_rental_days} days" if booking.estimated_rental_days else 'Not calculated'],
    ]
    
    dates_table = Table(dates_data, colWidths=[2.5*inch, 3.5*inch])
    dates_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#f5f5f5')),
        ('TEXTCOLOR', (0, 0), (-1, -1), colors.black),
        ('ALIGN', (0, 0), (0, -1), 'LEFT'),
        ('ALIGN', (1, 0), (1, -1), 'LEFT'),
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('FONTNAME', (1, 0), (1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, -1), 10),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
    ]))
    elements.append(dates_table)
    elements.append(Spacer(1, 0.3*inch))
    
    # Footer Note
    footer_note = Paragraph(
        f"<i>This is a receipt for the deposit payment of booking {booking.booking_number}. "
        f"The remaining balance of {currency_symbol}{float(booking.estimated_total_cost - booking.deposit_amount):,.2f} "
        f"is due upon pickup. Thank you for your business!</i>",
        ParagraphStyle(
            'Footer',
            parent=normal_style,
            fontSize=9,
            textColor=colors.grey,
            alignment=1,  # Center
            spaceBefore=20,
        )
    )
    elements.append(footer_note)
    
    # Build PDF
    doc.build(elements)
    
    # Get the value of the BytesIO buffer and write it to the response
    pdf = buffer.getvalue()
    buffer.close()
    
    # Create HTTP response with PDF
    response = HttpResponse(pdf, content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="Booking_Receipt_{booking.booking_number}.pdf"'
    
    return response
