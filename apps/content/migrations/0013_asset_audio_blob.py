from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('content', '0012_remove_question_content_question_type_skill_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='asset',
            name='audio_blob',
            field=models.BinaryField(blank=True, null=True),
        ),
    ]
