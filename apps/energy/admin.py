from django.contrib import admin

from arthexis.admin_evidence import EvidenceAdmin

from apps.demand.admin import ProductAdmin
from apps.demand.product_operations import ENERGY_OPERATIONS
from apps.energy.models import CustomerAccount, EnergyTariff, LedgerEntry, EnergyPurchaseReceipt


@admin.register(EnergyTariff)
class EnergyTariffAdmin(EvidenceAdmin):
    list_display = ("code", "price_mxn_per_kwh", "active")
    list_filter = ("active",)
    search_fields = ("code",)


@admin.register(CustomerAccount)
class CustomerAccountAdmin(EvidenceAdmin):
    list_display = ("key", "name", "balance_kwh", "active")
    list_filter = ("active",)
    search_fields = ("key", "name")


@admin.register(LedgerEntry)
class LedgerEntryAdmin(EvidenceAdmin):
    list_display = ("account", "delta_kwh", "source", "occurred_at")
    list_filter = ("source",)
    search_fields = ("external_reference",)


@admin.register(EnergyPurchaseReceipt)
class EnergyPurchaseReceiptAdmin(ProductAdmin):
    list_display = ("id", "account", "created_at", "owner_epoch")
    search_fields = ("payment_key", "digest")
    change_list_template = "admin/energy/energypurchasereceipt/change_list.html"
    catalog_operations = ENERGY_OPERATIONS
    operation_url_name = "energy_energypurchasereceipt_operations"
    changelist_url_name = "admin:energy_energypurchasereceipt_changelist"
    catalog_title = "Energy purchase fixture operations"
    catalog_label = "Energy purchase receipts"
    initial_operation = "arthexis_energy_purchase_inspect"
