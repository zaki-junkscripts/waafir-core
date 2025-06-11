document.addEventListener("DOMContentLoaded", function () {
  const actionSelectContainer = document.querySelector(".actions");
  const formElement = document.querySelector("#changelist-form");

  if (actionSelectContainer && formElement) {
    // Create a "Bulk Actions" placeholder option
    const selectElement = actionSelectContainer.querySelector("select");
    if (selectElement) {
      const bulkActionsOption = document.createElement("option");
      bulkActionsOption.value = "";
      bulkActionsOption.disabled = true;
      bulkActionsOption.selected = true;
      bulkActionsOption.textContent = "Bulk Actions";
      selectElement.insertBefore(bulkActionsOption, selectElement.firstChild);
    }

    // Move the actions container below the form
    const formParent = formElement.parentNode;
    formParent.insertBefore(actionSelectContainer, formElement.nextSibling);
  }
});
