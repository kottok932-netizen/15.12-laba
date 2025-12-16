from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.contrib import messages
from django.core.paginator import Paginator
from .models import Category, Product, Order, OrderItem
from .forms import OrderForm
from .cart import Cart


def index(request):
    categories = Category.objects.all()
    new_products = Product.objects.filter(is_active=True).order_by('-created_at')[:8]
    return render(request, 'shop/index.html', {
        'categories': categories,
        'new_products': new_products,
    })


def category_detail(request, slug):
    category = get_object_or_404(Category, slug=slug)
    products = Product.objects.filter(category=category, is_active=True)

    # Сортировка
    sort_by = request.GET.get('sort', 'newest')
    if sort_by == 'price_asc':
        products = products.order_by('price')
    elif sort_by == 'price_desc':
        products = products.order_by('-price')
    elif sort_by == 'newest':
        products = products.order_by('-created_at')

    # Пагинация
    paginator = Paginator(products, 12)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    return render(request, 'shop/category.html', {
        'category': category,
        'products': page_obj,
        'sort_by': sort_by,
    })


def product_detail(request, slug):
    product = get_object_or_404(Product, slug=slug, is_active=True)
    return render(request, 'shop/product_detail.html', {'product': product})


def cart_view(request):
    cart = Cart(request)
    return render(request, 'shop/cart.html', {'cart': cart})


def add_to_cart(request, product_id):
    product = get_object_or_404(Product, id=product_id, is_active=True)
    cart = Cart(request)

    # Проверяем доступное количество
    quantity = int(request.POST.get('quantity', 1))
    if quantity > product.stock:
        messages.error(request, f'Недостаточно товара на складе. Доступно: {product.stock}')
        return redirect('product_detail', slug=product.slug)

    cart.add(product, quantity)
    messages.success(request, f'Товар "{product.name}" добавлен в корзину')
    return redirect('cart')


def remove_from_cart(request, product_id):
    product = get_object_or_404(Product, id=product_id)
    cart = Cart(request)
    cart.remove(product)
    messages.success(request, f'Товар "{product.name}" удален из корзины')
    return redirect('cart')


def update_cart(request, product_id):
    if request.method == 'POST':
        product = get_object_or_404(Product, id=product_id)
        quantity = int(request.POST.get('quantity', 1))
        cart = Cart(request)

        if quantity <= 0:
            cart.remove(product)
        else:
            if quantity > product.stock:
                messages.error(request, f'Недостаточно товара на складе. Доступно: {product.stock}')
            else:
                cart.add(product, quantity, update_quantity=True)

        return redirect('cart')


def checkout(request):
    cart = Cart(request)

    if not cart:
        messages.warning(request, 'Ваша корзина пуста')
        return redirect('cart')

    if request.method == 'POST':
        form = OrderForm(request.POST)
        if form.is_valid():
            try:
                with transaction.atomic():
                    # Проверяем остатки перед созданием заказа
                    for item in cart:
                        product = Product.objects.get(id=item['product'].id)
                        if item['quantity'] > product.stock:
                            messages.error(request,
                                           f'Товара "{product.name}" недостаточно на складе. Доступно: {product.stock}')
                            return redirect('cart')

                    # Создаем заказ
                    order = form.save(commit=False)
                    if request.user.is_authenticated:
                        order.user = request.user
                    order.save()

                    total_price = 0
                    # Создаем позиции заказа и уменьшаем остатки
                    for item in cart:
                        product = Product.objects.get(id=item['product'].id)
                        order_item = OrderItem.objects.create(
                            order=order,
                            product=product,
                            quantity=item['quantity'],
                            price_at_purchase=item['price']
                        )
                        total_price += item['price'] * item['quantity']

                        # Уменьшаем остаток товара
                        product.stock -= item['quantity']
                        product.save()

                    order.total_price = total_price
                    order.save()

                    # Очищаем корзину
                    cart.clear()

                    messages.success(request, f'Заказ #{order.id} успешно оформлен!')
                    return redirect('orders')

            except Exception as e:
                messages.error(request, f'Произошла ошибка при оформлении заказа: {str(e)}')
    else:
        # Заполняем форму данными пользователя, если он авторизован
        initial_data = {}
        if request.user.is_authenticated and request.user.first_name and request.user.last_name:
            initial_data['full_name'] = f"{request.user.last_name} {request.user.first_name}"

        form = OrderForm(initial=initial_data)

    return render(request, 'shop/checkout.html', {
        'form': form,
        'cart': cart,
    })


@login_required
def user_orders(request):
    orders = Order.objects.filter(user=request.user).order_by('-created_at')
    return render(request, 'shop/orders.html', {'orders': orders})


def search(request):
    query = request.GET.get('q', '')
    if query:
        products = Product.objects.filter(
            is_active=True,
            name__icontains=query
        ) | Product.objects.filter(
            is_active=True,
            description__icontains=query
        )
    else:
        products = Product.objects.filter(is_active=True)

    paginator = Paginator(products, 12)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    return render(request, 'shop/category.html', {
        'products': page_obj,
        'query': query,
        'title': f'Результаты поиска: {query}' if query else 'Все товары',
    })