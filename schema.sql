CREATE TABLE type0 (
  id SERIAL PRIMARY KEY,
  customers TEXT NOT NULL,
  customers_id INTEGER NOT NULL
,
  FOREIGN KEY (customers_id) REFERENCES type0__customers(id)
,
  CHECK (customers IN ('LIST_TYPE'))
);

CREATE TABLE type0__customers (
  id SERIAL PRIMARY KEY,
  id INTEGER NOT NULL,
  name TEXT NOT NULL,
  email TEXT NOT NULL,
  phone TEXT NOT NULL,
  street TEXT NOT NULL,
  city TEXT NOT NULL,
  state TEXT NOT NULL,
  zip TEXT NOT NULL,
  orders TEXT NOT NULL,
  order_id INTEGER NOT NULL,
  date TEXT NOT NULL,
  total DOUBLE PRECISION NOT NULL,
  status TEXT NOT NULL,
  items TEXT NOT NULL,
  product_id INTEGER NOT NULL,
  name TEXT NOT NULL,
  quantity INTEGER NOT NULL,
  price DOUBLE PRECISION NOT NULL
,
  CHECK (name IN ('Alice Johnson'))
,
  CHECK (phone IN ('+1-555-0101'))
,
  CHECK (street IN ('123 Main St'))
,
  CHECK (city IN ('New York'))
,
  CHECK (state IN ('NY'))
,
  CHECK (zip IN ('10001'))
,
  CHECK (orders IN ('LIST_TYPE'))
,
  CHECK (status IN ('delivered'))
,
  CHECK (items IN ('LIST_TYPE'))
,
  CHECK (name IN ('Laptop'))
);
