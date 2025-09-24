from django.db import migrations, models

class Migration(migrations.Migration):

    dependencies = [
        ('attendance', '0006_alter_securitylog_ip_address_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='student',
            name='face_embedding',
            field=models.JSONField(blank=True, null=True),
        ),
    ]
