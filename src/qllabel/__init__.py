"""qllabel - Linux-native label designer/printer for the Brother QL-700."""
__version__ = "0.2.4"

_SHIPPING_API = ("split_shipping_label", "shipping_label_pages", "print_shipping_label",
                 "save_shipping_preview", "load_shipping_label", "ShippingLabelError")


def __getattr__(name):
    """Lazily expose the shipping-label helpers without importing Qt at package import."""
    if name in _SHIPPING_API:
        from . import shipping
        return getattr(shipping, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
