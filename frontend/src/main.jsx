import React from "react";
import ReactDOM from "react-dom/client";
import { Provider } from "react-redux";
import { applyMiddleware, combineReducers, createStore } from "redux";
import keplerGlReducer, { enhanceReduxMiddleware } from "@kepler.gl/reducers";
import "mapbox-gl/dist/mapbox-gl.css";
import App from "./App.jsx";
import "./styles.css";

const reducer = combineReducers({
  keplerGl: keplerGlReducer.initialState({
    uiState: { readOnly: false, currentModal: null },
  }),
});
const middleware = enhanceReduxMiddleware([]);
const store = createStore(reducer, {}, applyMiddleware(...middleware));

ReactDOM.createRoot(document.getElementById("root")).render(
  <Provider store={store}>
    <App />
  </Provider>,
);
