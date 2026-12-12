from django.db import migrations, models


# Migration generated to add order workflow status choices.
class Migration(migrations.Migration):

    dependencies = [
        ('ShopApp', '0004_shippingaddress_postal_code_order_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='order',
            name='status',
            field=models.CharField(choices=[('awaiting_payment', 'Awaiting payment'), ('paid', 'Paid'), ('processing', 'Processing'), ('shipped', 'Shipped'), ('completed', 'Completed'), ('cancelled', 'Cancelled')], default='awaiting_payment', max_length=20),
        ),
    ]
