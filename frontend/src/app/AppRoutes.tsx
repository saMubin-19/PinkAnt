import { Route, Routes } from "react-router";
import { RequireAuth } from "./RequireAuth";
import { PublicLayout } from "../components/layout/PublicLayout";
import { WorkspaceLayout } from "../components/layout/WorkspaceLayout";
import { RouteNotice } from "../components/ui/RouteNotice";
import { AdminCategoriesPage, SellerApplicationsPage } from "../features/admin/AdminPages";
import { CartPage } from "../features/cart/CartPage";
import { CategoryPage, HomePage, ProductDetailPage, ProductListingPage } from "../features/catalog/Pages";
import { AssistantPage } from "../features/assistant/AssistantPage";
import { CheckoutPage } from "../features/checkout/CheckoutPage";
import { LoginPage } from "../features/auth/LoginPage";
import { RegisterPage } from "../features/auth/RegisterPage";
import { MessagesPage } from "../features/messaging/MessagesPage";
import { OrderDetailPage, OrdersPage } from "../features/orders/OrderPages";
import { ProfilePage } from "../features/profile/ProfilePage";
import { SellerOrdersPage, SellerProductCreatePage, SellerProductDetailPage, SellerProductsPage } from "../features/seller/SellerPages";

export function AppRoutes() {
  return (
    <Routes>
      <Route element={<PublicLayout />}>
        <Route index element={<HomePage />} />
        <Route path="products" element={<ProductListingPage />} />
        <Route path="products/:productId" element={<ProductDetailPage />} />
        <Route path="categories/:categoryId" element={<CategoryPage />} />
        <Route path="assistant" element={<AssistantPage />} />
        <Route path="login" element={<LoginPage />} />
        <Route path="register" element={<RegisterPage />} />
        <Route element={<RequireAuth />}>
          <Route path="profile" element={<ProfilePage />} />
          <Route path="messages" element={<MessagesPage />} />
        </Route>
        <Route element={<RequireAuth roles={["customer"]} />}>
          <Route path="cart" element={<CartPage />} />
          <Route path="checkout" element={<CheckoutPage />} />
          <Route path="orders" element={<OrdersPage />} />
          <Route path="orders/:orderId" element={<OrderDetailPage />} />
        </Route>
      </Route>
      <Route element={<RequireAuth roles={["seller"]} />}>
        <Route element={<WorkspaceLayout kind="seller" />}>
          <Route path="seller/products" element={<SellerProductsPage />} />
          <Route path="seller/products/new" element={<SellerProductCreatePage />} />
          <Route path="seller/products/:productId" element={<SellerProductDetailPage />} />
          <Route path="seller/orders" element={<SellerOrdersPage />} />
          <Route path="seller/messages" element={<MessagesPage />} />
        </Route>
      </Route>
      <Route element={<RequireAuth roles={["admin"]} />}>
        <Route element={<WorkspaceLayout kind="admin" />}>
          <Route path="admin/seller-applications" element={<SellerApplicationsPage />} />
          <Route path="admin/categories" element={<AdminCategoriesPage />} />
        </Route>
      </Route>
      <Route path="*" element={<RouteNotice title="This page is not here" />} />
    </Routes>
  );
}
