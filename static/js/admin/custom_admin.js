document.addEventListener("DOMContentLoaded", function () {
  const actionSelectContainer = document.querySelector(".actions");
  const formElement = document.querySelector("#changelist-form");
  const resultsTable = document.querySelector(".card");

  if (actionSelectContainer && formElement && resultsTable) {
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
    
    // Create a container for the actions below the table
    const actionsAfterTableContainer = document.createElement("div");
    actionsAfterTableContainer.className = "actions-after-table mt-3";
    
    // Move the actions container below the table
    actionsAfterTableContainer.appendChild(actionSelectContainer);
    resultsTable.parentNode.insertBefore(actionsAfterTableContainer, resultsTable.nextSibling);
    
    // Add the actions container back to the form to ensure it's submitted
    formElement.appendChild(actionsAfterTableContainer);
  }
});
