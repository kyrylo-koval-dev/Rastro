
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('ShopApp', '0008_productreview'),
    ]

    operations = [
        migrations.AddField(
            model_name='productreview',
            name='is_sample',
            field=models.BooleanField(default=False),
        ),
    ]
