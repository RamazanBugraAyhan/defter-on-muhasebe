def get_or_create_named(model, company, name, **defaults):
    """'Diğer (kendim yazacağım)' ile yazılan ada karşılık gelen kaydı bulur, yoksa oluşturur.

    Örnek: faturada listede olmayan bir cari adı yazılırsa o cari kartı otomatik açılır.
    """
    qs = model.objects.filter(company=company, name__iexact=name)
    if model.__name__ == "Category":  # aynı ad hem gelir hem gider kategorisi olabilir
        qs = qs.filter(kind=defaults.get("kind"))
    obj = qs.first()
    if obj is None:
        return model.objects.create(company=company, name=name, **defaults)
    if model.__name__ == "Contact" and defaults.get("kind") and obj.kind not in (defaults["kind"], "both"):
        obj.kind = "both"  # cari artık hem müşteri hem tedarikçi olarak kullanılıyor
        obj.save(update_fields=["kind"])
    return obj
