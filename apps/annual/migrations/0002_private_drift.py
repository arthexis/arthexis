import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('annual', '0001_initial'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='Drift',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('number', models.PositiveIntegerField(unique=True)),
                ('epoch', models.PositiveBigIntegerField()),
                ('name', models.CharField(max_length=160)),
                ('operator_description', models.TextField()),
                ('root_event', models.TextField()),
                ('root_date', models.DateField(blank=True, null=True)),
                ('precision', models.CharField(blank=True, choices=[('year', 'Year'), ('month', 'Month'), ('day', 'Day')], max_length=5, null=True)),
                ('premise', models.TextField()),
                ('consequences', models.TextField(blank=True)),
                ('owner', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='+', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'abstract': False,
                'default_permissions': (),
            },
        ),
        migrations.CreateModel(
            name='DriftCampaign',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('campaign', models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name='+', to='annual.campaign')),
                ('drift', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='+', to='annual.drift')),
            ],
            options={
                'abstract': False,
                'default_permissions': (),
            },
        ),
        migrations.CreateModel(
            name='DriftDerivedEvent',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('role', models.CharField(choices=[('precursor', 'Precursor'), ('trigger', 'Trigger'), ('consequence', 'Consequence')], max_length=11)),
                ('article', models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name='+', to='annual.article')),
                ('drift', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='+', to='annual.drift')),
            ],
            options={
                'abstract': False,
                'default_permissions': (),
            },
        ),
        migrations.CreateModel(
            name='DriftHistoricalReference',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('reason', models.TextField()),
                ('article', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='+', to='annual.article')),
                ('drift', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='+', to='annual.drift')),
                ('revision', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='+', to='annual.revision')),
            ],
            options={
                'abstract': False,
                'default_permissions': (),
            },
        ),
        migrations.AddConstraint(
            model_name='drift',
            constraint=models.CheckConstraint(condition=models.Q(('number__range', (1, 98472))), name='annual_drift_range'),
        ),
        migrations.AddConstraint(
            model_name='drift',
            constraint=models.CheckConstraint(condition=models.Q(('epoch__gte', 1)), name='annual_drift_epoch'),
        ),
        migrations.AddConstraint(
            model_name='drift',
            constraint=models.CheckConstraint(condition=models.Q(models.Q(('precision__isnull', True), ('root_date__isnull', True)), models.Q(('precision__isnull', False), ('root_date__isnull', False), models.Q(('precision', 'day'), models.Q(('precision', 'month'), ('root_date__day', 1)), models.Q(('precision', 'year'), ('root_date__day', 1), ('root_date__month', 1)), _connector='OR')), _connector='OR'), name='annual_drift_date_precision'),
        ),
        migrations.AddConstraint(
            model_name='driftderivedevent',
            constraint=models.CheckConstraint(condition=models.Q(('role__in', ('precursor', 'trigger', 'consequence'))), name='annual_drift_role'),
        ),
        migrations.AddConstraint(
            model_name='drifthistoricalreference',
            constraint=models.UniqueConstraint(fields=('drift', 'article'), name='annual_drift_reference'),
        ),
    ]
